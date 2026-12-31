# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""From a done payment transaction paid in crypto assets to receipt (or
refund) movements of the crypto sub-ledger (spec section E.1, R39-R46)."""

import logging
from datetime import date, datetime, timezone

import psycopg2

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_date

from odoo.addons.account_crypto_ledger.models.account_crypto_place import NETWORKS
from odoo.addons.account_crypto_ledger.models.crypto_tools import (
    CONTEXT,
    DECIMAL_RE,
    local_datetime,
    quantity_to_decimal,
    quantize_money,
    share,
    to_decimal,
)

from .account_payment import CRYPTO_GROUPS

_logger = logging.getLogger(__name__)

MANAGER_GROUP = "account_crypto_ledger.group_crypto_manager"
ACTIVITY_TYPE = "payment_crypto_receipt.mail_activity_type_crypto_receipt"
NETWORK_CODES = {code for code, __ in NETWORKS}
REF_KEYS = ("invoice", "payment", "txid", "order")
# R39: name of the unique index of account.crypto.movement (provider, payment)
UNIQUE_INDEX = "account_crypto_movement_crypto_payment_unique"


class PaymentTransaction(models.Model):
    _name = "payment.transaction"
    _inherit = ["payment.transaction", "mail.thread", "mail.activity.mixin"]

    crypto_movement_ids = fields.One2many(
        "account.crypto.movement",
        "payment_transaction_id",
        string="Crypto movements",
        readonly=True,
        groups=CRYPTO_GROUPS,
    )
    crypto_pending = fields.Boolean(
        string="Crypto receipt pending",
        readonly=True,
        copy=False,
        index=True,
        help="The payment was recorded, but not the crypto assets received: see "
        "the reason, fix it and retry. A job retries every hour.",
    )
    crypto_error = fields.Text(
        string="Reason", readonly=True, copy=False, help="Why the receipt is pending."
    )

    @api.model_create_multi
    def create(self, vals_list):
        """The activities of R39 need a chatter; creating a transaction stays
        as quiet as in Community: no creation message, no follower."""
        transactions = super(
            PaymentTransaction,
            self.with_context(mail_create_nolog=True, mail_create_nosubscribe=True),
        ).create(vals_list)
        return transactions.with_env(self.env)

    # ------------------------------------------------------------------
    # contract with provider modules (R40)
    def _crypto_receipt_lines(self):
        """What the processor reports for this transaction, one dict per coin
        payment (spec R40): ``coin``, ``network``, ``quantity``, ``price``,
        ``price_time``, ``received_time``, ``processor_fee_quantity``,
        ``surcharge_quantity``, ``place_key``, ``refs`` and ``final``.

        Provider modules (M6, M7 and others) override it for their
        transactions. The default is an empty list: no crypto data, and
        Community's payment is all there is to record."""
        self.ensure_one()
        return []

    # ------------------------------------------------------------------
    # messages (R4: Spanish wording of the spec)
    @api.model
    def _crypto_message_no_place(self, coin, network, provider):
        return self.env._(
            "Assign a place for %(coin)s on the %(network)s network on provider "
            "%(provider)s.",
            coin=coin,
            network=network,
            provider=provider,
        )

    @api.model
    def _crypto_message_not_covered(self, coins):
        return self.env._(
            "The value received in %s does not cover the recorded payment.", coins
        )

    @api.model
    def _crypto_message_duplicate(self, ref, provider):
        return self.env._(
            "Payment %(ref)s of provider %(provider)s is already recorded in another "
            "receipt.",
            ref=ref,
            provider=provider,
        )

    @api.model
    def _crypto_message_locked(self, day, locks):
        return self.env._(
            "The crypto receipt is dated %(date)s, in a locked period (%(locks)s). "
            "Open the period or add a lock exception, then retry.",
            date=format_date(self.env, day),
            locks=locks,
        )

    @api.model
    def _crypto_message_error(self, error):
        return self.env._("The crypto receipt could not be recorded: %s", error)

    # ------------------------------------------------------------------
    # when (R39)
    def _post_process(self):
        """After Community has created, posted and reconciled the payment,
        record what was received in crypto assets. Nothing here can make the
        payment fail or change (R39)."""
        result = super()._post_process()
        self.filtered(lambda tx: tx.state == "done")._crypto_record_receipts()
        return result

    def _crypto_can_record(self):
        self.ensure_one()
        payment = self.payment_id
        return bool(
            self.state == "done"
            and self.operation != "validation"
            and payment
            and payment.state not in ("draft", "canceled", "rejected")
        )

    def _crypto_record_receipts(self):
        """Record the receipts of the transactions that can have one. This is
        a system step, like Community's creation of the payment from the
        provider's notification: it runs with superuser rights whoever
        triggers it (the button checks its own group first)."""
        for tx in self.sudo():
            if tx._crypto_can_record():
                tx.with_company(tx.company_id)._crypto_record_one()
        return True

    def _crypto_record_one(self):
        """Record the receipts of one transaction inside a savepoint; on any
        failure roll the savepoint back and flag the transaction (R39)."""
        self.ensure_one()
        attempt = {"refs": []}
        error = None
        posted = False
        try:
            with self.env.cr.savepoint():
                posted = self._crypto_post_receipts(attempt)
        except psycopg2.errors.UniqueViolation as exc:
            if exc.diag.constraint_name == UNIQUE_INDEX:
                error = self._crypto_after_duplicate(attempt["refs"])
            else:
                error = self._crypto_message_error(exc.pgerror or str(exc))
        except psycopg2.OperationalError:
            # a concurrent update or a lock: let Odoo retry the whole
            # transaction, as it does for Community's own code
            raise
        except (UserError, ValidationError) as exc:
            error = exc.args[0]
        except Exception as exc:
            _logger.warning(
                "The crypto receipt of transaction %s could not be recorded.",
                self.reference,
                exc_info=True,
            )
            error = self._crypto_message_error(exc)
        if error:
            self._crypto_set_pending(error)
        elif posted or self.crypto_pending:
            self._crypto_clear_pending()
        return posted

    def _crypto_recorded_movements(self, refs):
        """The movements, not cancelled, that already record these provider
        payments (unique key of R39: provider and payment reference)."""
        self.ensure_one()
        Movement = self.env["account.crypto.movement"].sudo()
        if not refs:
            return Movement
        return Movement.search(
            [
                ("crypto_provider_id", "=", self.provider_id.id),
                ("crypto_payment_ref", "in", list(refs)),
                ("state", "!=", "cancelled"),
            ]
        )

    def _crypto_after_duplicate(self, refs):
        """The database refused a second receipt of a provider payment: another
        run recorded it at the same time. Nothing to report if that run was for
        this transaction and recorded everything; otherwise the reason."""
        recorded = self._crypto_recorded_movements(refs)
        others = recorded.filtered(lambda m: m.payment_transaction_id != self)
        if others:
            return self._crypto_message_duplicate(
                others[0].crypto_payment_ref, self.provider_id.name
            )
        if set(recorded.mapped("crypto_payment_ref")) >= set(refs):
            return None
        return self._crypto_message_duplicate(", ".join(refs), self.provider_id.name)

    # ------------------------------------------------------------------
    # pending flag, activity, retry (R39)
    def _crypto_set_pending(self, message):
        """Flag the transaction, log the reason and give each treasury
        manager of the company an activity (R39). The log and the activities
        are best effort: nothing here may undo Community's payment."""
        self.ensure_one()
        self.sudo().write({"crypto_pending": True, "crypto_error": message})
        try:
            with self.env.cr.savepoint():
                self._crypto_notify_pending(message)
        except psycopg2.OperationalError:
            raise
        except Exception:
            _logger.warning(
                "Could not log or notify the pending crypto receipt of %s.",
                self.reference,
                exc_info=True,
            )

    def _crypto_notify_pending(self, message):
        self.env["account.crypto.log"]._crypto_log(
            "error",
            self.env._(
                "Crypto receipt of %(tx)s pending: %(reason)s",
                tx=self.reference,
                reason=message,
            )[:250],
            record=self,
            company=self.company_id,
            details={"reason": message},
        )
        activity_type = self.env.ref(ACTIVITY_TYPE)
        tx = self.sudo()
        current = tx.activity_ids.filtered(
            lambda act: act.activity_type_id == activity_type
        )
        users = (
            self.env.ref(MANAGER_GROUP)
            .sudo()
            .all_user_ids.filtered(
                lambda user: user.active
                and not user.share
                and self.company_id in user.company_ids
            )
        )
        for user in users:
            mine = current.filtered(lambda act, user=user: act.user_id == user)
            if mine:
                mine.note = message
                continue
            tx.activity_schedule(
                ACTIVITY_TYPE,
                summary=self.env._("Crypto receipt pending"),
                note=message,
                user_id=user.id,
            )

    def _crypto_clear_pending(self):
        """The receipt is recorded: the flag goes, the managers' activities
        are marked done."""
        self.ensure_one()
        was_pending = self.crypto_pending
        self.sudo().write({"crypto_pending": False, "crypto_error": False})
        if not was_pending:
            return
        try:
            with self.env.cr.savepoint():
                self.sudo().activity_feedback(
                    [ACTIVITY_TYPE],
                    feedback=self.env._("The crypto receipt was recorded."),
                )
        except psycopg2.OperationalError:
            raise
        except Exception:
            _logger.warning(
                "Could not close the activities of the crypto receipt of %s.",
                self.reference,
                exc_info=True,
            )

    def action_crypto_retry(self):
        """The button "Reintentar" (R39)."""
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(
                self.env._("Only crypto treasury managers can retry a crypto receipt.")
            )
        self._crypto_record_receipts()
        return True

    @api.model
    def _cron_crypto_retry_pending(self):
        """The hourly job "Criptoactivos: reintentar cobros pendientes"."""
        self.search([("crypto_pending", "=", True)])._crypto_record_receipts()

    # ------------------------------------------------------------------
    # reading the provider's lines (R40)
    @api.model
    def _crypto_utc(self, value):
        """A naive UTC datetime from what a provider module gives."""
        if not value:
            return False
        if isinstance(value, datetime):
            if value.tzinfo:
                value = value.astimezone(timezone.utc).replace(tzinfo=None)
            return value
        if isinstance(value, date):
            return datetime(value.year, value.month, value.day)
        if isinstance(value, int | float):
            return datetime.fromtimestamp(value, timezone.utc).replace(tzinfo=None)
        return fields.Datetime.to_datetime(value)

    def _crypto_parse_line(self, line, index):
        code = str(line.get("coin") or "").strip().upper()
        coin = self.env["account.crypto.coin"].search([("code", "=", code)], limit=1)
        if not coin:
            raise UserError(
                self.env._("The crypto asset %s is not registered.", code or "?")
            )
        network = line.get("network")
        if network not in NETWORK_CODES:
            raise UserError(
                self.env._(
                    "The network %(network)s reported for %(coin)s is not known.",
                    network=network,
                    coin=code,
                )
            )
        quantity = coin._crypto_parse(line.get("quantity"))
        fee = coin._crypto_parse(line.get("processor_fee_quantity") or "0")
        surcharge = coin._crypto_parse(line.get("surcharge_quantity") or "0")
        refund = self.operation == "refund"
        if (
            quantity <= 0
            or fee < 0
            or surcharge < 0
            or surcharge > quantity
            or (not refund and fee >= quantity)
        ):
            raise UserError(
                self.env._(
                    "The quantities the provider reported for %s do not add up.", code
                )
            )
        price_text = str(line.get("price") or "").strip().replace(",", "")
        if not DECIMAL_RE.match(price_text) or to_decimal(price_text) <= 0:
            raise UserError(
                self.env._("The provider reported no valid price for %s.", code)
            )
        refs = {
            key: str(value)
            for key, value in (line.get("refs") or {}).items()
            if key in REF_KEYS and value
        }
        received = self._crypto_utc(line.get("received_time")) or fields.Datetime.now()
        return {
            "coin": coin,
            "network": network,
            "key": line.get("place_key") or f"{code}:{network}",
            "atomic": quantity,
            "fee": fee,
            "surcharge": surcharge,
            "price_text": price_text,
            "price": to_decimal(price_text),
            "price_time": self._crypto_utc(line.get("price_time")) or received,
            "received": received,
            "refs": refs,
            # TODO: question 4 on issue #272: key of a payment without refs
            "ref": refs.get("payment")
            or refs.get("txid")
            or f"{self.reference}/{index + 1}",
            "final": bool(line.get("final")),
        }

    def _crypto_check_lock(self, day):
        """R22, R23: Community moves an entry dated in a locked period to the
        first open day; the receipt's entry would then not be on the date of
        its movement. The receipt waits instead, until the period is open or
        the user has a lock exception."""
        # TODO: question 1 on issue #272: wait, or accept Community's date?
        locks = self.company_id._get_lock_date_violations(
            day, fiscalyear=True, sale=False, purchase=False, tax=False, hard=True
        )
        if locks:
            raise UserError(
                self._crypto_message_locked(
                    day, self.env["res.company"]._format_lock_dates(locks)
                )
            )

    def _crypto_outstanding(self):
        """The payment's outstanding line(s) M2 clears (R43, R46)."""
        payment = self.payment_id
        lines = payment.move_id.line_ids.filtered(
            lambda line: line.account_id == payment.outstanding_account_id
            and line.account_id.reconcile
        )
        if not lines:
            raise UserError(
                self.env._(
                    "The payment %s has no outstanding line that can be reconciled.",
                    payment.name,
                )
            )
        return lines

    # ------------------------------------------------------------------
    # posting (R42-R46)
    def _crypto_post_receipts(self, attempt):
        """Create and post the movements of the provider payments not recorded
        yet; return whether anything was posted. Raises on any problem; the
        caller rolls back."""
        self.ensure_one()
        lines = self._crypto_receipt_lines() or []
        if not lines:
            return False
        items = [
            self._crypto_parse_line(line, index) for index, line in enumerate(lines)
        ]
        final = [item for item in items if item["final"]]
        refs = [item["ref"] for item in final]
        if len(set(refs)) != len(refs):
            duplicated = next(ref for ref in refs if refs.count(ref) > 1)
            raise UserError(
                self._crypto_message_duplicate(duplicated, self.provider_id.name)
            )
        recorded = self._crypto_recorded_movements(refs)
        others = recorded.filtered(lambda m: m.payment_transaction_id != self)
        if others:
            raise UserError(
                self._crypto_message_duplicate(
                    others[0].crypto_payment_ref, self.provider_id.name
                )
            )
        done = set(recorded.mapped("crypto_payment_ref"))
        new = [item for item in final if item["ref"] not in done]
        refund = self.operation == "refund"
        if not new:
            if final:
                return False
            coins = ", ".join(sorted({item["coin"].code for item in items}))
            raise UserError(
                self.env._("The refund in %s is not final yet.", coins)
                if refund
                else self._crypto_message_not_covered(coins)
            )
        attempt["refs"] = [item["ref"] for item in new]
        for item in new:
            item["place"] = self.provider_id._crypto_place_for(item["key"])
            if not item["place"]:
                raise UserError(
                    self._crypto_message_no_place(
                        item["coin"].code, item["network"], self.provider_id.name
                    )
                )
        company = self.company_id
        tz = company._crypto_tz()
        policy = self.env["account.crypto.policy"]._crypto_policy_at(
            company,
            min(local_datetime(item["received"], tz).date() for item in new),
        )
        for item in new:
            self._crypto_check_lock(local_datetime(item["received"], tz).date())
        outstanding = self._crypto_outstanding()
        self._crypto_values(new)
        this = self.with_context(
            crypto_operation=self.env._("Receipt from a payment provider")
        )
        if refund:
            movements, counterpart = this._crypto_refund_plan(new, outstanding)
        else:
            movements, counterpart = this._crypto_receipt_plan(
                new, outstanding, policy, has_recorded=bool(recorded)
            )
        movements._crypto_post(counterpart, ref=self.reference)
        return True

    def _crypto_values(self, items):
        """R42: value in the transaction currency, rounded to it, then in the
        company currency at the date of Community's payment."""
        currency = self.currency_id
        company = self.company_id
        when = self.payment_id.date

        def to_company(amount):
            return to_decimal(
                currency._convert(float(amount), company.currency_id, company, when)
            )

        for item in items:
            decimals = item["coin"].decimals
            for key in ("atomic", "fee", "surcharge"):
                quantity = quantity_to_decimal(item[key], decimals)
                item[f"{key}_tx"] = quantize_money(
                    CONTEXT.multiply(quantity, item["price"]), currency
                )
            item["value_tx"] = item.pop("atomic_tx")
            item["value_co"] = to_company(item["value_tx"])
            item["fee_co"] = to_company(item["fee_tx"])
        return items

    def _crypto_price(self, item):
        """R14: the processor's price is recorded and used."""
        refs = item["refs"]
        return self.env["account.crypto.price"].create(
            {
                "company_id": self.company_id.id,
                "coin_id": item["coin"].id,
                "quote_currency_id": self.currency_id.id,
                "price_text": item["price_text"],
                "time": item["price_time"],
                "source": "processor",
                "reference": refs.get("invoice")
                or refs.get("order")
                or self.provider_reference
                or self.reference,
            }
        )

    def _crypto_movement_vals(self, item, kind, **values):
        return {
            "company_id": self.company_id.id,
            "kind": kind,
            "place_id": item["place"].id,
            "time": item["received"],
            "price_id": item["price_record"].id,
            "partner_id": self.partner_id.commercial_partner_id.id,
            "document_ref": f"payment.transaction,{self.id}",
            "external_refs": item["refs"],
            "payment_transaction_id": self.id,
            **values,
        }

    def _crypto_receipt_plan(self, items, outstanding, policy, has_recorded):
        """R42-R44: one receipt per coin payment, and the counterpart lines of
        their one entry."""
        currency = self.currency_id
        company = self.company_id
        Movement = self.env["account.crypto.movement"]
        open_tx = to_decimal(sum(outstanding.mapped("amount_residual_currency")))
        open_co = to_decimal(sum(outstanding.mapped("amount_residual")))
        # TODO: question 6 on issue #272: a payment already matched elsewhere
        if open_tx <= 0 and not has_recorded:
            raise UserError(
                self.env._(
                    "The payment %s has no outstanding line that can be reconciled.",
                    self.payment_id.name,
                )
            )
        open_tx = max(open_tx, 0)
        open_co = max(open_co, 0)
        received = sum((item["value_tx"] for item in items), to_decimal(0))
        surcharge = sum((item["surcharge_tx"] for item in items), to_decimal(0))
        difference = received - open_tx
        unit = to_decimal(currency.rounding)
        if difference < 0 and -difference > unit * len(items):
            coins = ", ".join(sorted({item["coin"].code for item in items}))
            raise UserError(self._crypto_message_not_covered(coins))

        movements = Movement
        for item in items:
            item["price_record"] = self._crypto_price(item)
            net_value = item["value_co"] - item["fee_co"]
            values = {
                "quantity_atomic": str(item["atomic"] - item["fee"]),
                "fair_value": float(net_value),
                "cost": float(net_value),
                "crypto_provider_id": self.provider_id.id,
                "crypto_payment_ref": item["ref"],
            }
            if item["fee"]:
                values.update(
                    {
                        "fee_quantity_atomic": str(item["fee"]),
                        "fee_asset": item["coin"].code,
                        "fee_value": float(item["fee_co"]),
                    }
                )
            movements |= Movement.create(
                self._crypto_movement_vals(item, "receipt", **values)
            )

        def account(field):
            result = policy[field]
            if not result:
                raise UserError(
                    self.env._(
                        "An account of the crypto policy is missing for this movement."
                    )
                )
            return result

        lines = []
        fees = sum((item["fee_co"] for item in items), to_decimal(0))
        if fees:
            lines.append(
                {
                    "account": account("fee_account_id"),
                    "balance": fees,
                    "name": self.env._("Processor fee"),
                }
            )
        if open_tx or open_co:
            lines.append(
                {
                    "account": outstanding.account_id,
                    "balance": -open_co,
                    "currency": currency,
                    "amount_currency": -open_tx,
                    "partner": outstanding.partner_id[:1],
                    "name": self.payment_id.name,
                    "reconcile": outstanding.filtered(lambda line: not line.reconciled),
                }
            )
        to_surcharge = min(surcharge, difference) if difference > 0 else 0
        to_customer = difference - to_surcharge if difference > 0 else 0
        surcharge_co = self._crypto_to_company(to_surcharge)
        customer_co = self._crypto_to_company(to_customer)
        if surcharge_co:
            lines.append(
                {
                    "account": account("surcharge_account_id"),
                    "balance": -surcharge_co,
                    "name": self.env._("Network-cost surcharge"),
                }
            )
        if to_customer:
            partner = self.partner_id.commercial_partner_id
            lines.append(
                {
                    "account": partner.with_company(
                        company
                    ).property_account_receivable_id,
                    "balance": -customer_co,
                    "currency": currency,
                    "amount_currency": -to_decimal(to_customer),
                    "partner": partner,
                    "name": self.env._("Paid in excess in crypto assets"),
                }
            )
        total = sum((item["value_co"] for item in items), to_decimal(0))
        rounding = total - open_co - surcharge_co - customer_co
        if rounding:
            lines.append(
                {
                    "account": account(
                        "gain_account_id" if rounding > 0 else "loss_account_id"
                    ),
                    "balance": -rounding,
                    "name": self.env._("Rounding of the crypto receipt"),
                }
            )
        return movements, lines

    def _crypto_to_company(self, amount):
        if not amount:
            return to_decimal(0)
        company = self.company_id
        return to_decimal(
            self.currency_id._convert(
                float(amount), company.currency_id, company, self.payment_id.date
            )
        )

    def _crypto_refund_plan(self, items, outstanding):
        """R46: the refund payment's outstanding line is cleared by refund
        movements, with the rules of R37 ``document_amount``: the payment's
        amount is the proceeds, the difference with the coins' carrying amount
        is a gain or loss. Coins the processor keeps are a processor fee."""
        # TODO: questions 2, 3 and 5 on issue #272: the outstanding account,
        # settling the credit note in full, and the fee on top of the quantity
        Movement = self.env["account.crypto.movement"]
        currency = self.company_id.currency_id
        open_tx = to_decimal(sum(outstanding.mapped("amount_residual_currency")))
        open_co = to_decimal(sum(outstanding.mapped("amount_residual")))
        if open_co >= 0:
            raise UserError(
                self.env._(
                    "The payment %s has no outstanding line that can be reconciled.",
                    self.payment_id.name,
                )
            )
        proceeds = -open_co
        total = sum((item["value_co"] for item in items), to_decimal(0))
        given = to_decimal(0)
        movements = Movement
        for index, item in enumerate(items):
            item["price_record"] = self._crypto_price(item)
            if index == len(items) - 1:
                part = proceeds - given
            else:
                part = share(proceeds, item["value_co"], total, currency)
            given += part
            refund = Movement.create(
                self._crypto_movement_vals(
                    item,
                    "refund",
                    quantity_atomic=str(-item["atomic"]),
                    fair_value=float(item["value_co"]),
                    proceeds=float(part),
                    crypto_provider_id=self.provider_id.id,
                    crypto_payment_ref=item["ref"],
                )
            )
            movements |= refund
            if item["fee"]:
                fee = Movement.create(
                    self._crypto_movement_vals(
                        item,
                        "processor_fee",
                        quantity_atomic=str(-item["fee"]),
                        fair_value=float(item["fee_co"]),
                        paired_movement_id=refund.id,
                    )
                )
                refund.write(
                    {
                        "fee_quantity_atomic": str(item["fee"]),
                        "fee_asset": item["coin"].code,
                        "fee_value": float(item["fee_co"]),
                    }
                )
                movements |= fee
        lines = [
            {
                "account": outstanding.account_id,
                "balance": proceeds,
                "currency": self.currency_id,
                "amount_currency": -open_tx,
                "partner": outstanding.partner_id[:1],
                "name": self.payment_id.name,
                "reconcile": outstanding.filtered(lambda line: not line.reconciled),
            }
        ]
        return movements, lines
