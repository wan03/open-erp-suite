# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Manual operations on a place (spec R34, R35)."""

from markupsafe import Markup, escape

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..models.crypto_tools import CONTEXT, decimal_text, quantize_money, to_decimal


class AccountCryptoOperationMixin(models.AbstractModel):
    """What every operation wizard has: a place, a time, a price, and a
    preview of the journal entries before posting (R34)."""

    _name = "account.crypto.operation.mixin"
    _description = "Crypto operation wizard"

    place_id = fields.Many2one("account.crypto.place", required=True)
    company_id = fields.Many2one(related="place_id.company_id")
    company_currency_id = fields.Many2one(related="company_id.currency_id")
    coin_id = fields.Many2one(related="place_id.coin_id")
    time = fields.Datetime(
        required=True, default=lambda self: self._crypto_default_time()
    )
    price_id = fields.Many2one(
        "account.crypto.price",
        string="Recorded price",
        domain="[('coin_id', '=', coin_id), ('company_id', '=', company_id)]",
    )
    price_text = fields.Char(
        string="Price", help="Typed price per unit; recorded as a manual price."
    )
    price_currency_id = fields.Many2one(
        "res.currency",
        string="Price currency",
        default=lambda self: self.env.ref("base.USD", raise_if_not_found=False),
    )
    preview_html = fields.Html(
        string="Preview", compute="_compute_preview_html", sanitize=False
    )

    def _crypto_price_record(self, coin, new, text=None, currency=None, time=None):
        """The price to use: the recorded one, or a manual price typed in
        the wizard (R14)."""
        text = text if text is not None else self.price_text
        if not text and self.price_id and coin == self.coin_id:
            return self.price_id
        if not text:
            return None
        Price = self.env["account.crypto.price"]
        vals = {
            "company_id": self.company_id.id,
            "coin_id": coin.id,
            "quote_currency_id": (currency or self.price_currency_id).id,
            "price_text": str(text).strip().replace(",", ""),
            "time": time or self.time,
            "source": "manual",
            "reference": self.env.user.name,
        }
        if new:
            if to_decimal(vals["price_text"]) <= 0:
                raise UserError(self.env._("A price is a positive number."))
            return Price.new(vals)
        return Price.create(vals)

    def _crypto_new_movement(self, new, **vals):
        Movement = self.env["account.crypto.movement"]
        vals.setdefault("company_id", self.company_id.id)
        vals.setdefault("time", self.time)
        return Movement.new(vals) if new else Movement.create(vals)

    def _crypto_fee_group(self, new, fee_text, kind="network_fee"):
        """A fee paid in coins is a disposal of its own (R27)."""
        if not fee_text or not to_decimal(fee_text):
            return []
        fee = self.coin_id._crypto_parse(fee_text)
        price = self._crypto_price_record(self.coin_id, new)
        if not price:
            raise UserError(self.env._("A fee paid in crypto assets needs a price."))
        movement = self._crypto_new_movement(
            new,
            kind=kind,
            place_id=self.place_id.id,
            quantity_atomic=str(-fee),
            price_id=price.id if not new else price,
            fair_value=float(self._crypto_fee_value(fee, price)),
        )
        return [(movement, [], None)]

    def _crypto_fee_value(self, atomic, price):
        return self.env["account.crypto.movement"]._crypto_value(
            self.coin_id, atomic, price, self.company_id, self._crypto_local_date()
        )

    def _crypto_default_time(self):
        return fields.Datetime.now()

    def _crypto_local_date(self):
        from ..models.crypto_tools import local_datetime

        return local_datetime(self.time, self.company_id._crypto_tz()).date()

    def _crypto_groups(self, new):
        """[(movements, counterpart lines, picks)], posted in order, one
        journal entry each."""
        raise NotImplementedError()

    def _crypto_ready(self):
        return bool(self.place_id)

    def _compute_preview_html(self):
        Movement = self.env["account.crypto.movement"]
        for wizard in self:
            if not wizard._crypto_ready():
                wizard.preview_html = False
                continue
            try:
                plans = []
                for movements, lines, picks in wizard._crypto_groups(new=True):
                    plans.append(
                        movements._crypto_plan(
                            lines, picks, after=plans[-1] if plans else None
                        )
                    )
                wizard.preview_html = Movement._crypto_preview_html(plans)
            except (UserError, ValidationError, ValueError) as error:
                wizard.preview_html = Markup(
                    "<div class='alert alert-warning mb-0'>%s</div>"
                ) % escape(str(error.args[0] if error.args else error))

    def action_post(self):
        self.ensure_one()
        if (
            not self.env.user.has_group("account_crypto_ledger.group_crypto_manager")
            and not self.env.su
        ):
            raise UserError(
                self.env._("Only crypto treasury managers record crypto operations.")
            )
        movements = self.env["account.crypto.movement"]
        this = self.with_context(crypto_operation=self._description)
        for group, lines, picks in this._crypto_groups(new=False):
            group._crypto_post(lines, picks)
            movements |= group
        return movements._crypto_action_open()


class AccountCryptoMovementActions(models.Model):
    _inherit = "account.crypto.movement"

    def _crypto_action_open(self):
        action = {
            "type": "ir.actions.act_window",
            "name": self.env._("Crypto movements"),
            "res_model": "account.crypto.movement",
            "domain": [("id", "in", self.ids)],
            "view_mode": "list,form",
        }
        if len(self) == 1:
            action.update({"view_mode": "form", "res_id": self.id})
        return action


def _money_journal_domain():
    return "[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]"


class AccountCryptoPurchaseWizard(models.TransientModel):
    """ "Registrar compra": coins bought with money (R34)."""

    _name = "account.crypto.purchase.wizard"
    _inherit = "account.crypto.operation.mixin"
    _description = "Record purchase"

    quantity_text = fields.Char(string="Quantity", required=True)
    journal_id = fields.Many2one(
        "account.journal",
        string="Paid from",
        required=True,
        domain=_money_journal_domain(),
    )
    journal_currency_id = fields.Many2one(
        "res.currency", compute="_compute_journal_currency"
    )
    amount = fields.Monetary(
        string="Amount paid", currency_field="journal_currency_id", required=True
    )

    @api.depends("journal_id")
    def _compute_journal_currency(self):
        for wizard in self:
            wizard.journal_currency_id = (
                wizard.journal_id.currency_id or wizard.company_id.currency_id
            )

    @api.depends("place_id", "time", "quantity_text", "journal_id", "amount")
    def _compute_preview_html(self):
        return super()._compute_preview_html()

    def _crypto_ready(self):
        return bool(
            self.place_id and self.quantity_text and self.journal_id and self.amount
        )

    def _crypto_groups(self, new):
        coin = self.coin_id
        atomic = coin._crypto_parse(self.quantity_text)
        if atomic <= 0:
            raise UserError(self.env._("The quantity must be positive."))
        currency = self.journal_currency_id
        amount = quantize_money(self.amount, currency)
        price_text = decimal_text(
            CONTEXT.divide(amount, to_decimal(self.quantity_text))
        )
        price = self._crypto_price_record(coin, new, price_text, currency)
        date = self._crypto_local_date()
        Movement = self.env["account.crypto.movement"]
        cost = quantize_money(
            CONTEXT.multiply(
                amount, Movement._crypto_rate(currency, self.company_id, date)
            ),
            self.company_id.currency_id,
        )
        movement = self._crypto_new_movement(
            new,
            kind="purchase",
            place_id=self.place_id.id,
            quantity_atomic=str(atomic),
            price_id=price if new else price.id,
            fair_value=float(cost),
            cost=float(cost),
        )
        lines = [
            {
                "account": self.journal_id.default_account_id,
                "balance": -cost,
                "currency": currency,
                "amount_currency": -amount,
                "name": self.env._("Purchase of %(coin)s", coin=coin.code),
            }
        ]
        return [(movement, lines, None)]


class AccountCryptoTransferWizard(models.TransientModel):
    """ "Registrar traslado": to another place of the same coin (R18,
    R34), with a network fee in coins."""

    _name = "account.crypto.transfer.wizard"
    _inherit = "account.crypto.operation.mixin"
    _description = "Record transfer"

    destination_id = fields.Many2one(
        "account.crypto.place",
        string="To",
        required=True,
        domain="[('id', '!=', place_id), ('coin_id', '=', coin_id), "
        "('company_id', '=', company_id)]",
    )
    quantity_text = fields.Char(string="Quantity received", required=True)
    fee_text = fields.Char(string="Network fee")

    @api.depends(
        "place_id",
        "destination_id",
        "time",
        "quantity_text",
        "fee_text",
        "price_id",
        "price_text",
        "price_currency_id",
    )
    def _compute_preview_html(self):
        return super()._compute_preview_html()

    def _crypto_ready(self):
        return bool(self.place_id and self.destination_id and self.quantity_text)

    def _crypto_groups(self, new):
        if self.destination_id.coin_id != self.coin_id or (
            self.destination_id.company_id != self.company_id
        ):
            raise UserError(
                self.env._("A transfer goes to a place of the same asset and company.")
            )
        atomic = self.coin_id._crypto_parse(self.quantity_text)
        if atomic <= 0:
            raise UserError(self.env._("The quantity must be positive."))
        groups = self._crypto_fee_group(new, self.fee_text)
        out = self._crypto_new_movement(
            new,
            kind="transfer_out",
            place_id=self.place_id.id,
            quantity_atomic=str(-atomic),
        )
        incoming = self._crypto_new_movement(
            new,
            kind="transfer_in",
            place_id=self.destination_id.id,
            quantity_atomic=str(atomic),
            paired_movement_id=out if new else out.id,
        )
        if not new:
            out.paired_movement_id = incoming
            if groups:
                fee = groups[0][0]
                fee.paired_movement_id = out
                out.fee_quantity_atomic = fee.quantity_atomic.lstrip("-")
                out.fee_asset = self.coin_id.code
        return groups + [(out + incoming, [], None)]


class AccountCryptoSaleWizard(models.TransientModel):
    """ "Registrar venta manual": coins sold outside any connector, for
    money or for another crypto asset (R34, R27, R33)."""

    _name = "account.crypto.sale.wizard"
    _inherit = "account.crypto.operation.mixin"
    _description = "Record manual sale"

    quantity_text = fields.Char(string="Quantity sold", required=True)
    target = fields.Selection(
        [("money", "Money"), ("coin", "Another crypto asset")],
        string="Sold for",
        required=True,
        default="money",
    )
    journal_id = fields.Many2one(
        "account.journal", string="Money received in", domain=_money_journal_domain()
    )
    journal_currency_id = fields.Many2one(
        "res.currency", compute="_compute_journal_currency"
    )
    net_amount = fields.Monetary(
        string="Net amount received", currency_field="journal_currency_id"
    )
    fee_amount = fields.Monetary(
        string="Fee",
        currency_field="journal_currency_id",
        help="Fee kept by the buyer.",
    )
    destination_id = fields.Many2one(
        "account.crypto.place",
        string="Received at",
        domain="[('coin_id', '!=', coin_id), ('company_id', '=', company_id)]",
    )
    received_text = fields.Char(string="Quantity received")
    pick_ids = fields.One2many("account.crypto.lot.pick", "sale_wizard_id")
    show_picks = fields.Boolean(compute="_compute_show_picks")

    @api.depends("journal_id")
    def _compute_journal_currency(self):
        for wizard in self:
            wizard.journal_currency_id = (
                wizard.journal_id.currency_id or wizard.company_id.currency_id
            )

    @api.depends("place_id", "time")
    def _compute_show_picks(self):
        Policy = self.env["account.crypto.policy"]
        for wizard in self:
            policy = (
                Policy._crypto_policy_at(
                    wizard.company_id, wizard._crypto_local_date(), raise_if_none=False
                )
                if wizard.place_id
                else Policy
            )
            wizard.show_picks = policy.cost_method == "specific"

    @api.onchange("place_id", "show_picks")
    def _onchange_picks(self):
        if self.show_picks and self.place_id and not self.pick_ids:
            lots = self.env["account.crypto.lot"].search(
                [("place_id", "=", self.place_id.id), ("state", "=", "open")]
            )
            self.pick_ids = [Command.create({"lot_id": lot.id}) for lot in lots]

    @api.depends(
        "place_id",
        "time",
        "quantity_text",
        "target",
        "journal_id",
        "net_amount",
        "fee_amount",
        "destination_id",
        "received_text",
        "price_text",
        "price_currency_id",
        "pick_ids.quantity_text",
    )
    def _compute_preview_html(self):
        return super()._compute_preview_html()

    def _crypto_ready(self):
        if not (self.place_id and self.quantity_text):
            return False
        if self.target == "money":
            return bool(self.journal_id and self.net_amount)
        return bool(self.destination_id and self.received_text and self.price_text)

    def _crypto_picks(self, movement):
        if not self.show_picks:
            return None
        picks = [
            (pick.lot_id, self.coin_id._crypto_parse(pick.quantity_text))
            for pick in self.pick_ids
            if pick.quantity_text
        ]
        return {movement: picks} if picks else None

    def _crypto_groups(self, new):
        coin = self.coin_id
        atomic = coin._crypto_parse(self.quantity_text)
        if atomic <= 0:
            raise UserError(self.env._("The quantity must be positive."))
        Movement = self.env["account.crypto.movement"]
        company = self.company_id
        date = self._crypto_local_date()
        if self.target == "money":
            currency = self.journal_currency_id
            net = quantize_money(self.net_amount, currency)
            fee = quantize_money(self.fee_amount or 0, currency)
            gross = net + fee
            price = self._crypto_price_record(
                coin,
                new,
                decimal_text(CONTEXT.divide(gross, to_decimal(self.quantity_text))),
                currency,
            )
            rate = Movement._crypto_rate(currency, company, date)
            proceeds = quantize_money(CONTEXT.multiply(net, rate), company.currency_id)
            movement = self._crypto_new_movement(
                new,
                kind="conversion_out",
                place_id=self.place_id.id,
                quantity_atomic=str(-atomic),
                price_id=price if new else price.id,
                fair_value=float(
                    quantize_money(CONTEXT.multiply(gross, rate), company.currency_id)
                ),
                proceeds=float(proceeds),
                fee_value=float(
                    quantize_money(CONTEXT.multiply(fee, rate), company.currency_id)
                ),
                fee_asset=currency.name if fee else False,
                target_currency_id=currency.id,
            )
            lines = [
                {
                    "account": self.journal_id.default_account_id,
                    "balance": proceeds,
                    "currency": currency,
                    "amount_currency": net,
                    "name": self.env._("Sale of %(coin)s", coin=coin.code),
                }
            ]
            return [(movement, lines, self._crypto_picks(movement))]
        target = self.destination_id
        received = target.coin_id._crypto_parse(self.received_text)
        if received <= 0:
            raise UserError(self.env._("The quantity received must be positive."))
        price = self._crypto_price_record(target.coin_id, new)
        fair = Movement._crypto_value(target.coin_id, received, price, company, date)
        out = self._crypto_new_movement(
            new,
            kind="conversion_out",
            place_id=self.place_id.id,
            quantity_atomic=str(-atomic),
            fair_value=float(fair),
            proceeds=float(fair),
            target_coin_id=target.coin_id.id,
        )
        incoming = self._crypto_new_movement(
            new,
            kind="conversion_in",
            place_id=target.id,
            quantity_atomic=str(received),
            price_id=price if new else price.id,
            fair_value=float(fair),
            cost=float(fair),
            paired_movement_id=out if new else out.id,
        )
        if not new:
            out.paired_movement_id = incoming
        group = out + incoming
        return [(group, [], self._crypto_picks(out))]


class AccountCryptoLotPick(models.TransientModel):
    """A quantity picked from a lot under specific identification (R26)."""

    _name = "account.crypto.lot.pick"
    _description = "Lot picked for a disposal"

    sale_wizard_id = fields.Many2one("account.crypto.sale.wizard", ondelete="cascade")
    lot_id = fields.Many2one("account.crypto.lot", required=True)
    acquired_at = fields.Datetime(related="lot_id.acquired_at")
    remaining_display = fields.Char(related="lot_id.remaining_display")
    remaining_cost = fields.Monetary(related="lot_id.remaining_cost")
    currency_id = fields.Many2one(related="lot_id.currency_id")
    quantity_text = fields.Char(string="Quantity taken")


class AccountCryptoOtherOutWizard(models.TransientModel):
    """ "Registrar salida": a gift, a loss or a theft, booked to an
    account the user chooses (R34)."""

    _name = "account.crypto.other.out.wizard"
    _inherit = "account.crypto.operation.mixin"
    _description = "Record other out"

    quantity_text = fields.Char(string="Quantity", required=True)
    account_id = fields.Many2one(
        "account.account",
        string="Account",
        required=True,
        domain="[('company_ids', 'in', company_id)]",
    )
    reason = fields.Char()

    @api.depends(
        "place_id",
        "time",
        "quantity_text",
        "account_id",
        "price_id",
        "price_text",
        "price_currency_id",
    )
    def _compute_preview_html(self):
        return super()._compute_preview_html()

    def _crypto_ready(self):
        return bool(
            self.place_id
            and self.quantity_text
            and self.account_id
            and (self.price_id or self.price_text)
        )

    def _crypto_groups(self, new):
        atomic = self.coin_id._crypto_parse(self.quantity_text)
        if atomic <= 0:
            raise UserError(self.env._("The quantity must be positive."))
        price = self._crypto_price_record(self.coin_id, new)
        if not price:
            raise UserError(
                self.env._("An other out needs a price for its fair value.")
            )
        fair = self._crypto_fee_value(atomic, price)
        movement = self._crypto_new_movement(
            new,
            kind="other_out",
            place_id=self.place_id.id,
            quantity_atomic=str(-atomic),
            price_id=price if new else price.id,
            fair_value=float(fair),
            proceeds=float(fair),
            external_refs={"note": self.reason} if self.reason else False,
        )
        lines = [
            {
                "account": self.account_id,
                "balance": fair,
                "name": self.reason or self.env._("Other out"),
            }
        ]
        return [(movement, lines, None)]


class AccountCryptoOpeningWizard(models.TransientModel):
    """ "Saldo inicial": lots held before going live (R34)."""

    _name = "account.crypto.opening.wizard"
    _inherit = "account.crypto.operation.mixin"
    _description = "Opening balance"

    account_id = fields.Many2one(
        "account.account",
        string="Counterpart account",
        required=True,
        domain="[('company_ids', 'in', company_id)]",
    )
    line_ids = fields.One2many(
        "account.crypto.opening.line", "wizard_id", string="Lots"
    )

    @api.depends(
        "place_id",
        "time",
        "account_id",
        "line_ids.acquired_at",
        "line_ids.quantity_text",
        "line_ids.cost",
        "line_ids.tax_basis",
    )
    def _compute_preview_html(self):
        return super()._compute_preview_html()

    def _crypto_ready(self):
        return bool(self.place_id and self.account_id and self.line_ids)

    def _crypto_groups(self, new):
        movements = self.env["account.crypto.movement"]
        total = 0
        for line in self.line_ids:
            atomic = self.coin_id._crypto_parse(line.quantity_text)
            if atomic <= 0:
                raise UserError(self.env._("Each lot has a positive quantity."))
            cost = quantize_money(line.cost, self.company_id.currency_id)
            movement = self._crypto_new_movement(
                new,
                kind="opening",
                place_id=self.place_id.id,
                quantity_atomic=str(atomic),
                lot_acquired_at=line.acquired_at,
                cost=float(cost),
                tax_basis=line.tax_basis,
            )
            movements += movement
            total += cost
        lines = [
            {
                "account": self.account_id,
                "balance": -total,
                "name": self.env._("Opening balance of %s", self.coin_id.code),
            }
        ]
        return [(movements.with_context(crypto_basis_given=True), lines, None)]


class AccountCryptoOpeningLine(models.TransientModel):
    _name = "account.crypto.opening.line"
    _description = "Opening lot"

    wizard_id = fields.Many2one("account.crypto.opening.wizard", ondelete="cascade")
    currency_id = fields.Many2one(related="wizard_id.company_currency_id")
    acquired_at = fields.Datetime(string="Acquired at", required=True)
    quantity_text = fields.Char(string="Quantity", required=True)
    cost = fields.Monetary(required=True)
    tax_basis = fields.Monetary(required=True)
