# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Receipts of a coin set to convert feed its queue (spec R45, R53) and
wake the engine (R54 ``on_receipt``)."""

from decimal import ROUND_DOWN, Decimal

from odoo import api, fields, models

from odoo.addons.account_crypto_ledger.models.account_crypto_movement import (
    ACQUISITIONS,
)


class AccountCryptoMovement(models.Model):
    _inherit = "account.crypto.movement"

    crypto_queue_atomic = fields.Char(
        string="Queued for conversion (atomic units)",
        readonly=True,
        copy=False,
        help="The share of this receipt added to the conversion queue (R45).",
    )
    conversion_pending = fields.Boolean(
        string="Pending conversion", compute="_compute_conversion_pending"
    )

    @api.model
    def _selection_document_models(self):
        return super()._selection_document_models() + [
            ("account.crypto.conversion", self.env._("Conversion"))
        ]

    def _compute_conversion_pending(self):
        """A queued receipt is pending while the conversions of its coin have
        not yet taken its share, oldest receipts first (R45, R53)."""
        Rule = self.env["account.crypto.conversion.rule"]
        for movement in self:
            movement.conversion_pending = False
            if (
                movement.state != "posted"
                or movement.kind != "receipt"
                or not int(movement.crypto_queue_atomic or 0)
            ):
                continue
            taken = Rule._crypto_taken_atomic(movement.company_id, movement.coin_id)
            before = self.sudo().search(
                [
                    ("company_id", "=", movement.company_id.id),
                    ("coin_id", "=", movement.coin_id.id),
                    ("kind", "=", "receipt"),
                    ("state", "=", "posted"),
                    "|",
                    ("time", "<", movement.time),
                    "&",
                    ("time", "=", movement.time),
                    ("id", "<=", movement.id),
                ]
            )
            queued = sum(int(other.crypto_queue_atomic or 0) for other in before)
            movement.conversion_pending = queued > taken

    def _crypto_apply(self, plan, ref=None):
        move = super()._crypto_apply(plan, ref=ref)
        self._crypto_queue_receipts()
        return move

    def _crypto_queue_receipts(self):
        Setting = self.env["account.crypto.coin.setting"]
        Rule = self.env["account.crypto.conversion.rule"].sudo()
        wake = False
        for movement in self:
            if movement.kind not in ACQUISITIONS:
                continue
            company, coin = movement.company_id, movement.coin_id
            if Setting._crypto_on_receipt(company, coin) != "convert":
                continue
            wake = True
            if movement.kind != "receipt":
                continue
            rule = Rule.search(
                [("company_id", "=", company.id), ("coin_id", "=", coin.id)], limit=1
            )
            share = Decimal(str(rule.share_pct if rule else 100))
            queued = (
                Decimal(movement._crypto_atomic()) * share / Decimal(100)
            ).to_integral_value(rounding=ROUND_DOWN)
            movement.sudo().crypto_queue_atomic = str(int(queued))
        if wake:
            cron = self.env.ref(
                "account_crypto_conversion.ir_cron_crypto_conversions",
                raise_if_not_found=False,
            )
            if cron:
                cron.sudo()._trigger()
