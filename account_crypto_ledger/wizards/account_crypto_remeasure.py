# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Period-end remeasurement (spec R28-R30)."""

import datetime

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..models.crypto_tools import utc_naive


class AccountCryptoRemeasureWizard(models.TransientModel):
    _name = "account.crypto.remeasure.wizard"
    _description = "Period-end remeasurement"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    date = fields.Date(required=True, default=fields.Date.context_today)
    price_line_ids = fields.One2many(
        "account.crypto.remeasure.price", "wizard_id", string="Closing prices typed"
    )
    summary_html = fields.Html(compute="_compute_summary_html", sanitize=False)

    def _crypto_policy(self):
        return self.env["account.crypto.policy"]._crypto_policy_at(
            self.company_id, self.date
        )

    def _crypto_cutoff(self):
        """The cut-off of the date (P12) as a naive UTC datetime."""
        hour, minute, second = self._crypto_policy()._crypto_cutoff()
        local = datetime.datetime.combine(
            self.date, datetime.time(hour, minute, second)
        )
        return utc_naive(local, self.company_id._crypto_tz())

    def _crypto_places(self):
        lots = self.env["account.crypto.lot"].search(
            [("company_id", "=", self.company_id.id), ("state", "=", "open")]
        )
        return lots.place_id.sorted(lambda p: (p.coin_id.code, p.name))

    def _crypto_connector_price(self, coin, cutoff):
        """Extension point for P11 ``connector_ticker`` (R29): a connector
        module returns a price record taken now from an exchange's ticker,
        or an empty one. Without a connector, only prices recorded or typed
        are used."""
        return self.env["account.crypto.price"]

    def _crypto_price(self, coin, new):
        cutoff = self._crypto_cutoff()
        typed = self.price_line_ids.filtered(lambda line: line.coin_id == coin)[:1]
        Price = self.env["account.crypto.price"]
        if typed:
            vals = {
                "company_id": self.company_id.id,
                "coin_id": coin.id,
                "quote_currency_id": typed.currency_id.id,
                "price_text": typed.price_text,
                "time": cutoff,
                "source": "manual",
                "reference": self.env.user.name,
            }
            return Price.new(vals) if new else Price.create(vals)
        policy = self._crypto_policy()
        if (
            policy.closing_price_source == "connector_ticker"
            and self.date == fields.Date.context_today(self)
            and not new
        ):
            price = self._crypto_connector_price(coin, cutoff)
            if price:
                return price
        day_start = utc_naive(
            datetime.datetime.combine(self.date, datetime.time(0, 0, 0)),
            self.company_id._crypto_tz(),
        )
        price = Price.search(
            [
                ("company_id", "=", self.company_id.id),
                ("coin_id", "=", coin.id),
                ("time", ">=", day_start),
                ("time", "<=", cutoff),
            ],
            order="time desc, id desc",
            limit=1,
        )
        if not price:
            raise UserError(
                self.env["account.crypto.movement"]._crypto_missing_price_message(
                    coin, self.date
                )
            )
        return price

    def _crypto_movements(self, new):
        Movement = self.env["account.crypto.movement"]
        cutoff = self._crypto_cutoff()
        movements = Movement
        prices = {}
        for place in self._crypto_places():
            coin = place.coin_id
            if coin not in prices:
                prices[coin] = self._crypto_price(coin, new)
            vals = {
                "company_id": self.company_id.id,
                "kind": "remeasurement",
                "place_id": place.id,
                "time": cutoff,
                "quantity_atomic": "0",
                "price_id": prices[coin] if new else prices[coin].id,
            }
            movements += Movement.new(vals) if new else Movement.create(vals)
        return movements

    @api.depends(
        "company_id", "date", "price_line_ids.price_text", "price_line_ids.coin_id"
    )
    def _compute_summary_html(self):
        Movement = self.env["account.crypto.movement"]
        for wizard in self:
            try:
                movements = wizard._crypto_movements(new=True)
                if not movements:
                    wizard.summary_html = Markup("<p>%s</p>") % self.env._(
                        "No crypto assets are held."
                    )
                    continue
                plan = movements._crypto_plan()
                wizard.summary_html = wizard._crypto_table(plan, movements) + (
                    Movement._crypto_preview_html([plan])
                )
            except (UserError, ValidationError) as error:
                wizard.summary_html = Markup(
                    "<div class='alert alert-warning mb-0'>%s</div>"
                ) % escape(str(error.args[0]))

    def _crypto_table(self, plan, movements):
        rows = Markup()
        for movement in movements:
            carrying = sum(
                lot.carrying_amount
                for lot in movement.place_id.lot_ids
                if lot.state == "open"
            )
            values = plan.values[movement]
            price = movement.price_id
            rows += Markup(
                "<tr><td>%s</td><td>%s</td><td class='text-end'>%s</td>"
                "<td class='text-end'>%s</td><td>%s</td><td class='text-end'>%s</td>"
                "<td class='text-end'>%s</td><td class='text-end'>%s</td></tr>"
            ) % (
                movement.place_id.name,
                movement.place_id.coin_id.code,
                movement.place_id.quantity_display,
                f"{carrying:,.2f}",
                f"{price.price_text} {price.quote_currency_id.name} ({price.time})",
                f"{values.get('fair_value', 0.0):,.2f}",
                f"{carrying + values.get('remeasure_amount', 0.0):,.2f}",
                f"{values.get('remeasure_amount', 0.0):,.2f}",
            )
        return Markup(
            "<table class='table table-sm o_crypto_remeasure'><thead><tr>"
            "<th>%s</th><th>%s</th><th class='text-end'>%s</th><th class='text-end'>%s"
            "</th><th>%s</th><th class='text-end'>%s</th><th class='text-end'>%s</th>"
            "<th class='text-end'>%s</th></tr></thead><tbody>%s</tbody></table>"
        ) % (
            self.env._("Place"),
            self.env._("Crypto asset"),
            self.env._("Quantity"),
            self.env._("Carrying amount"),
            self.env._("Price used"),
            self.env._("Fair value"),
            self.env._("Target carrying amount"),
            self.env._("Adjustment"),
            rows,
        )

    def action_post(self):
        """One remeasurement movement per place with an adjustment, and one
        journal entry for all of them (R28)."""
        self.ensure_one()
        movements = self.with_context(
            crypto_operation=self._description
        )._crypto_movements(new=False)
        if not movements:
            raise UserError(self.env._("No crypto assets are held."))
        plan = movements._crypto_plan()
        keep = movements.filtered(lambda m: plan.values[m].get("remeasure_amount"))
        (movements - keep).unlink()
        if not keep:
            return {"type": "ir.actions.act_window_close"}
        keep._crypto_post()
        return keep._crypto_action_open()


class AccountCryptoRemeasurePrice(models.TransientModel):
    _name = "account.crypto.remeasure.price"
    _description = "Closing price typed in the remeasurement"

    wizard_id = fields.Many2one("account.crypto.remeasure.wizard", ondelete="cascade")
    coin_id = fields.Many2one(
        "account.crypto.coin", string="Crypto asset", required=True
    )
    price_text = fields.Char(string="Price", required=True)
    currency_id = fields.Many2one(
        "res.currency",
        required=True,
        default=lambda self: self.env.ref("base.USD", raise_if_not_found=False),
    )
