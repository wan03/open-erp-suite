# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Movements of the crypto sub-ledger and the engine that posts them
(spec section D)."""

from decimal import Decimal

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from .crypto_tools import (
    CONTEXT,
    clean_rate,
    format_quantity,
    local_datetime,
    quantity_to_decimal,
    quantize_money,
    share,
    to_decimal,
)

KINDS = [
    ("receipt", "Receipt from a customer"),
    ("purchase", "Purchase"),
    ("conversion_in", "In from a conversion"),
    ("transfer_in", "In from a transfer"),
    ("transfer_out", "Out by transfer"),
    ("conversion_out", "Out by conversion"),
    ("network_fee", "Network fee"),
    ("processor_fee", "Processor fee"),
    ("exchange_fee", "Exchange fee"),
    ("refund", "Refund to a customer"),
    ("supplier_payment", "Payment to a supplier"),
    ("other_out", "Other out"),
    ("remeasurement", "Period-end remeasurement"),
    ("opening", "Opening balance"),
]
ACQUISITIONS = {"receipt", "purchase", "conversion_in", "transfer_in", "opening"}
FEES = {"network_fee", "processor_fee", "exchange_fee"}
# kinds that take lots (R24); a transfer out takes lots without a gain
TAKES_LOTS = {
    "transfer_out",
    "conversion_out",
    "refund",
    "supplier_payment",
    "other_out",
}
TAKES_LOTS |= FEES
GAIN_KINDS = TAKES_LOTS - {"transfer_out"}
# kinds whose tax proceeds are the fair value given (R33)
FAIR_VALUE_GIVEN = FEES | {"refund", "supplier_payment"}
ZERO = Decimal(0)


class _Plan:
    """What posting a set of movements will do, computed without writing
    anything, so that wizards can preview it (R34)."""

    def __init__(self, company, policy):
        self.company = company
        self.currency = company.currency_id
        self.policy = policy
        self.lots = {}  # key -> lot state (dict)
        self.new_lots = []  # lot states created by the plan
        self.values = {}  # movement -> values to write
        self.allocations = {}  # movement -> list of allocation values
        self.lines = []  # journal item values
        self.quantity_deltas = {}  # place id -> atomic delta in the plan
        self.previous = None  # the movement planned just before

    def chain(self, other):
        """Plan after another plan that has not been written yet (preview of
        several entries in a row)."""
        self.lots = other.lots
        self.quantity_deltas = other.quantity_deltas
        return self

    def lot_state(self, lot):
        key = lot.id
        if key not in self.lots:
            self.lots[key] = {
                "key": key,
                "record": lot,
                "place": lot.place_id,
                "coin": lot.coin_id,
                "acquired": lot.acquired_at,
                "qty": int(lot.remaining_atomic or 0),
                "cost": to_decimal(lot.remaining_cost),
                "adj": to_decimal(lot.remaining_adjustment),
                "surplus": to_decimal(lot.remaining_surplus),
                "basis": to_decimal(lot.remaining_tax_basis),
                "name": lot.name,
            }
            self.lots[key]["before"] = {
                k: self.lots[key][k] for k in ("qty", "cost", "adj", "surplus", "basis")
            }
        return self.lots[key]


class AccountCryptoMovement(models.Model):
    """One line of the sub-ledger (spec R19-R21)."""

    _name = "account.crypto.movement"
    _description = "Crypto movement"
    _order = "time desc, id desc"
    _check_company_auto = True

    name = fields.Char(default="/", readonly=True, copy=False)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    place_id = fields.Many2one(
        "account.crypto.place", required=True, index=True, check_company=True
    )
    coin_id = fields.Many2one(related="place_id.coin_id", store=True)
    network = fields.Selection(related="place_id.network")
    kind = fields.Selection(KINDS, required=True)
    time = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    date = fields.Date(compute="_compute_date", store=True, index=True)
    lot_acquired_at = fields.Datetime(
        string="Lot acquired at",
        help="For opening balances: when the lot was acquired, if before the movement.",
    )
    quantity_atomic = fields.Char(
        string="Quantity (atomic units)",
        default="0",
        required=True,
        help="Signed whole number of the coin's smallest units.",
    )
    quantity = fields.Float(
        string="Quantity (display)",
        digits=(36, 18),
        compute="_compute_quantity",
        store=True,
        help="Copy of the quantity for display, search and grouping only.",
    )
    quantity_display = fields.Char(
        string="Quantity", compute="_compute_quantity_display"
    )
    price_id = fields.Many2one("account.crypto.price", string="Price used")
    fair_value = fields.Monetary()
    proceeds = fields.Monetary(string="Net proceeds")
    cost = fields.Monetary(string="Cost of the lots received")
    tax_basis = fields.Monetary(string="Tax basis of the lots received")
    cost_released = fields.Monetary()
    adjustment_released = fields.Monetary(string="Carrying adjustment released")
    surplus_released = fields.Monetary(string="Revaluation surplus released")
    tax_basis_released = fields.Monetary()
    carrying_released = fields.Monetary(string="Carrying amount released")
    book_gain = fields.Monetary(string="Book gain or loss")
    tax_gain = fields.Monetary(string="Tax gain or loss")
    tax_gain_empty = fields.Boolean(
        string="Tax gain to review",
        help="The tax policy gives no tax gain for this disposal: it is listed "
        "for review with the accountant (R33).",
    )
    remeasure_amount = fields.Monetary(string="Remeasurement adjustment")
    carrying_delta = fields.Monetary(
        help="Change of the place's carrying amount made by this movement."
    )
    cost_delta = fields.Monetary(help="Change of the place's cost.")
    basis_delta = fields.Monetary(help="Change of the place's tax basis.")
    fee_quantity_atomic = fields.Char(string="Fee quantity (atomic units)")
    fee_quantity = fields.Float(
        digits=(36, 18), compute="_compute_quantity", store=True
    )
    fee_asset = fields.Char()
    fee_value = fields.Monetary()
    partner_id = fields.Many2one("res.partner", string="Counterpart")
    document_ref = fields.Reference(
        selection="_selection_document_models", string="Linked document"
    )
    external_refs = fields.Json(string="External references")
    external_refs_text = fields.Char(
        string="External references (text)", compute="_compute_external_refs_text"
    )
    target_currency_id = fields.Many2one(
        "res.currency", string="Money received in", help="For conversions into money."
    )
    target_coin_id = fields.Many2one(
        "account.crypto.coin",
        string="Crypto asset received",
        help="For conversions into another crypto asset.",
    )
    paired_movement_id = fields.Many2one(
        "account.crypto.movement",
        string="Other side",
        help="The other side of a transfer or conversion.",
    )
    allocation_ids = fields.One2many("account.crypto.lot.allocation", "movement_id")
    created_lot_ids = fields.One2many("account.crypto.lot", "origin_movement_id")
    move_id = fields.Many2one("account.move", string="Journal entry", readonly=True)
    move_line_ids = fields.One2many("account.move.line", "crypto_movement_id")
    policy_id = fields.Many2one(
        "account.crypto.policy", string="Policy version", readonly=True
    )
    lot_snapshot = fields.Json(
        help="The lots before this movement, to restore them on cancellation."
    )
    state = fields.Selection(
        [("draft", "Draft"), ("posted", "Posted"), ("cancelled", "Cancelled")],
        required=True,
        default="draft",
        readonly=True,
    )
    reconcile_state = fields.Selection(
        [("none", "Not reconciled"), ("reconciled", "Reconciled with the source")],
        string="Reconciliation with the source",
        default="none",
        required=True,
    )

    # ------------------------------------------------------------------
    @api.model
    def _selection_document_models(self):
        """Models a movement may link to; other modules add theirs."""
        return [
            ("account.move", self.env._("Journal entry or invoice")),
            ("account.payment", self.env._("Payment")),
        ]

    @api.depends("time", "company_id")
    def _compute_date(self):
        for movement in self:
            movement.date = (
                local_datetime(movement.time, movement.company_id._crypto_tz()).date()
                if movement.time
                else False
            )

    @api.depends("quantity_atomic", "fee_quantity_atomic", "place_id.coin_id.decimals")
    def _compute_quantity(self):
        for movement in self:
            coin = movement.place_id.coin_id
            decimals = coin.decimals
            movement.quantity = float(
                quantity_to_decimal(movement.quantity_atomic, decimals)
            )
            movement.fee_quantity = float(
                quantity_to_decimal(movement.fee_quantity_atomic or 0, decimals)
            )

    @api.depends("quantity_atomic", "place_id.coin_id")
    def _compute_quantity_display(self):
        for movement in self:
            coin = movement.place_id.coin_id
            movement.quantity_display = (
                f"{format_quantity(movement.quantity_atomic or 0, coin.decimals)} "
                f"{coin.code}"
                if coin
                else ""
            )

    @api.depends("external_refs")
    def _compute_external_refs_text(self):
        for movement in self:
            movement.external_refs_text = movement._crypto_refs_text()

    def _crypto_refs_text(self):
        refs = self.external_refs or {}
        return ";".join(
            f"{key}={refs[key]}"
            for key in ("invoice", "payment", "txid", "order", "ledger")
            if refs.get(key)
        )

    @api.depends("name", "kind")
    def _compute_display_name(self):
        for movement in self:
            movement.display_name = (
                movement.name
                if movement.name != "/"
                else (
                    dict(self._fields["kind"]._description_selection(self.env)).get(
                        movement.kind, ""
                    )
                )
            )

    # ------------------------------------------------------------------
    # values
    @api.model
    def _crypto_rate(self, from_currency, company, date):
        """Company currency per unit of from_currency on a date, as a
        Decimal, from Community's rates."""
        if from_currency == company.currency_id:
            return Decimal(1)
        rate = self.env["res.currency"]._get_conversion_rate(
            from_currency, company.currency_id, company, date
        )
        return clean_rate(rate)

    @api.model
    def _crypto_value(self, coin, atomic, price, company, date, currency=None):
        """Value of a quantity at a price, rounded half-up in ``currency``
        (default: the company currency)."""
        currency = currency or company.currency_id
        quote = CONTEXT.multiply(
            quantity_to_decimal(abs(int(atomic)), coin.decimals),
            price._crypto_value(),
        )
        if price.quote_currency_id == currency:
            return quantize_money(quote, currency)
        in_company = CONTEXT.multiply(
            quote, self._crypto_rate(price.quote_currency_id, company, date)
        )
        if currency == company.currency_id:
            return quantize_money(in_company, currency)
        return quantize_money(
            CONTEXT.divide(in_company, self._crypto_rate(currency, company, date)),
            currency,
        )

    def _crypto_atomic(self):
        self.ensure_one()
        return int(self.quantity_atomic or 0)

    def _crypto_place_quantity(self, plan, place):
        posted = place._crypto_quantities().get(place.id, 0) if place.id else 0
        return posted + plan.quantity_deltas.get(place.id, 0)

    # ------------------------------------------------------------------
    # planning
    def _crypto_plan(self, lines=(), picks=None, after=None):
        """Compute the lots, allocations and journal items of posting the
        draft movements of ``self`` together, in order (R21-R33).

        ``lines`` are the counterpart journal items given by the caller
        (dicts with ``account``, ``balance``, optional ``currency``,
        ``amount_currency``, ``partner``, ``name``, ``reconcile``).
        ``picks`` maps a movement to a list of (lot, atomic quantity) chosen
        by a person under specific identification (R26).
        """
        if not self:
            raise UserError(self.env._("Nothing to post."))
        company = self[0].company_id
        policy = self.env["account.crypto.policy"]._crypto_policy_at(
            company, min(self.mapped("date"))
        )
        plan = _Plan(company, policy)
        if after:
            plan.chain(after)
        for movement in self:
            if movement.state != "draft":
                raise UserError(self.env._("Only draft movements can be posted."))
            movement.place_id._crypto_check_account()
            plan.values[movement] = {}
            plan.allocations[movement] = []
            atomic = movement._crypto_atomic()
            if movement.kind in ACQUISITIONS and atomic <= 0:
                raise UserError(self.env._("A movement in has a positive quantity."))
            if movement.kind in TAKES_LOTS and atomic >= 0:
                raise UserError(self.env._("A movement out has a negative quantity."))
            if movement.kind == "remeasurement":
                movement._crypto_plan_remeasurement(plan)
            elif movement.kind == "transfer_in":
                movement._crypto_plan_transfer_in(plan)
            elif movement.kind in ACQUISITIONS:
                movement._crypto_plan_acquisition(plan)
            else:
                movement._crypto_plan_disposal(plan, (picks or {}).get(movement))
            plan.quantity_deltas[movement.place_id.id] = (
                plan.quantity_deltas.get(movement.place_id.id, 0) + atomic
            )
            plan.previous = movement
        for line in lines:
            plan.lines.append(dict(line))
        total = sum((to_decimal(line["balance"]) for line in plan.lines), ZERO)
        if not plan.currency.is_zero(float(total)):
            raise UserError(
                self.env._("The journal entry does not balance by %s.", total)
            )
        return plan

    def _crypto_line(self, plan, account, balance, name=None, linked=True, **extra):
        if not account:
            raise UserError(
                self.env._(
                    "An account of the crypto policy is missing for this movement."
                )
            )
        plan.lines.append(
            {
                "account": account,
                "balance": balance,
                "name": name,
                "movement": self if linked else None,
                **extra,
            }
        )

    def _crypto_plan_acquisition(self, plan):
        cost = quantize_money(self.cost, plan.currency)
        basis = (
            quantize_money(self.tax_basis, plan.currency)
            if self.tax_basis or self.env.context.get("crypto_basis_given")
            else cost
        )
        pair = plan.previous
        if self.kind == "conversion_in" and pair is not None:
            # R33 on_money: a swap carries the tax basis over
            basis = plan.values[pair].get("carry_basis", cost)
        plan.new_lots.append(
            {
                "movement": self,
                "place": self.place_id,
                "coin": self.place_id.coin_id,
                "acquired": self.lot_acquired_at or self.time,
                "qty": self._crypto_atomic(),
                "cost": cost,
                "adj": ZERO,
                "surplus": ZERO,
                "basis": basis,
                "parent": None,
            }
        )
        plan.values[self].update(
            {
                "cost": float(cost),
                "tax_basis": float(basis),
                "carrying_delta": float(cost),
                "cost_delta": float(cost),
                "basis_delta": float(basis),
            }
        )
        if cost:
            self._crypto_line(
                plan, self.place_id.account_id, cost, name=self._crypto_label()
            )

    def _crypto_label(self):
        kinds = dict(self._fields["kind"]._description_selection(self.env))
        kind = kinds.get(self.kind)
        coin = self.place_id.coin_id
        return (
            f"{kind} {format_quantity(abs(self._crypto_atomic()), coin.decimals)} "
            f"{coin.code} - {self.place_id.name}"
        )

    def _crypto_pool(self, plan):
        """Open lots a disposal at this place may take (R24)."""
        Lot = self.env["account.crypto.lot"]
        domain = [
            ("company_id", "=", plan.company.id),
            ("coin_id", "=", self.place_id.coin_id.id),
            ("state", "=", "open"),
        ]
        if plan.policy.lot_pooling != "company":
            domain.append(("place_id", "=", self.place_id.id))
        states = [plan.lot_state(lot) for lot in Lot.search(domain)]
        for key, state in plan.lots.items():
            if state not in states and state["qty"] > 0:
                same_place = state["place"] == self.place_id
                if state["coin"] == self.place_id.coin_id and (
                    same_place or plan.policy.lot_pooling == "company"
                ):
                    states.append(state)
        return [state for state in states if state["qty"] > 0]

    def _crypto_order(self, plan, states):
        policy = plan.policy
        order = "fifo"
        if policy.cost_method == "specific":
            order = policy.specific_order or "fifo"

        def unit(state):
            return CONTEXT.divide(state["cost"] + state["adj"], Decimal(state["qty"]))

        def fifo_key(state):
            return (state["acquired"], state["key"])

        states = sorted(states, key=fifo_key)
        if order == "lifo":
            states = sorted(states, key=fifo_key, reverse=True)
        elif order == "hifo":
            states = sorted(states, key=unit, reverse=True)
        elif order == "lofo":
            states = sorted(states, key=unit)
        return states

    def _crypto_take(self, plan, picks):
        """Allocate the movement's quantity to lots; returns a list of
        (state, qty, cost, adj, surplus, basis)."""
        wanted = -self._crypto_atomic()
        coin = self.place_id.coin_id
        available = self._crypto_place_quantity(plan, self.place_id)
        if wanted > available:
            raise UserError(
                self.env._(
                    "Not enough %(coin)s at %(place)s: available %(available)s, "
                    "required %(required)s.",
                    coin=coin.code,
                    place=self.place_id.name,
                    available=format_quantity(available, coin.decimals),
                    required=format_quantity(wanted, coin.decimals),
                )
            )
        pool = self._crypto_pool(plan)
        if plan.policy.lot_pooling == "company" and self.kind == "transfer_out":
            return []  # lots are company-wide: a transfer moves no lot
        if picks:
            chosen = [(plan.lot_state(lot), int(qty)) for lot, qty in picks if int(qty)]
            if sum(qty for __, qty in chosen) != wanted:
                raise UserError(
                    self.env._(
                        "The quantities picked from the lots must add up to the "
                        "movement's quantity."
                    )
                )
            for state, qty in chosen:
                if state not in pool or qty > state["qty"]:
                    raise UserError(
                        self.env._("Lot %s does not have that quantity.", state["name"])
                    )
        else:
            chosen = []
            left = wanted
            for state in self._crypto_order(plan, pool):
                if not left:
                    break
                qty = min(state["qty"], left)
                chosen.append((state, qty))
                left -= qty
            if left:
                raise UserError(
                    self.env._(
                        "The lots of %(place)s do not hold %(qty)s %(coin)s.",
                        place=self.place_id.name,
                        qty=format_quantity(wanted, coin.decimals),
                        coin=coin.code,
                    )
                )
        if plan.policy.cost_method == "average":
            return self._crypto_take_average(plan, pool, chosen, wanted)
        taken = []
        for state, qty in chosen:
            if qty == state["qty"]:
                parts = {k: state[k] for k in ("cost", "adj", "surplus", "basis")}
            else:
                parts = {
                    k: share(state[k], qty, state["qty"], plan.currency)
                    for k in ("cost", "adj", "surplus", "basis")
                }
            state["qty"] -= qty
            for key, value in parts.items():
                state[key] -= value
            taken.append((state, qty, parts))
        return taken

    def _crypto_take_average(self, plan, pool, chosen, wanted):
        """R25: release the pool's average, then reset every remaining lot
        to its quantity × the new average, the newest lot taking the
        rounding difference."""
        keys = ("cost", "adj", "surplus", "basis")
        pool_qty = sum(state["qty"] for state in pool)
        totals = {k: sum((state[k] for state in pool), ZERO) for k in keys}
        released = {
            k: totals[k]
            if wanted == pool_qty
            else share(totals[k], wanted, pool_qty, plan.currency)
            for k in keys
        }
        taken = []
        given = {k: ZERO for k in keys}
        for index, (state, qty) in enumerate(chosen):
            if index == len(chosen) - 1:
                parts = {k: released[k] - given[k] for k in keys}
            else:
                parts = {
                    k: share(released[k], qty, wanted, plan.currency) for k in keys
                }
            for k in keys:
                given[k] += parts[k]
            state["qty"] -= qty
            taken.append((state, qty, parts))
        left_qty = pool_qty - wanted
        remaining = [state for state in pool if state["qty"] > 0]
        remaining.sort(key=lambda state: (state["acquired"], state["key"]))
        for k in keys:
            left = totals[k] - released[k]
            assigned = ZERO
            for index, state in enumerate(remaining):
                if index == len(remaining) - 1:
                    state[k] = left - assigned
                else:
                    state[k] = share(left, state["qty"], left_qty, plan.currency)
                    assigned += state[k]
        for state in pool:
            if not state["qty"]:
                for k in keys:
                    state[k] = ZERO
        return taken

    def _crypto_holding_days(self, plan, acquired):
        tz = plan.company._crypto_tz()
        start = local_datetime(acquired, tz).date()
        end = local_datetime(self.time, tz).date()
        days = (end - start).days
        term = "long" if days > plan.policy._crypto_long_term_days() else "short"
        return days, term

    def _crypto_tax_mode(self, plan):
        """('computed', tax proceeds), ('carry', None) or ('empty', None)
        (R33)."""
        proceeds = to_decimal(self.proceeds)
        if plan.policy.tax_gain_timing == "each_disposal":
            if self.kind in FAIR_VALUE_GIVEN or (
                self.kind == "other_out" and self.fair_value
            ):
                return "computed", to_decimal(self.fair_value)
            return "computed", proceeds
        if self.kind == "conversion_out" and self.target_currency_id:
            return "computed", proceeds
        if self.kind == "conversion_out" and self.target_coin_id:
            return "carry", None
        return "empty", None

    def _crypto_plan_disposal(self, plan, picks):
        currency = plan.currency
        taken = self._crypto_take(plan, picks)
        totals = {
            k: sum((parts[k] for __, __, parts in taken), ZERO)
            for k in ("cost", "adj", "surplus", "basis")
        }
        carrying = totals["cost"] + totals["adj"]
        wanted = -self._crypto_atomic()
        values = plan.values[self]
        values.update(
            {
                "cost_released": float(totals["cost"]),
                "adjustment_released": float(totals["adj"]),
                "surplus_released": float(totals["surplus"]),
                "tax_basis_released": float(totals["basis"]),
                "carrying_released": float(carrying),
                "carrying_delta": float(-carrying),
                "cost_delta": float(-totals["cost"]),
                "basis_delta": float(-totals["basis"]),
            }
        )
        if self.kind == "transfer_out":
            values["transfer_parts"] = taken
            for state, qty, parts in taken:
                days, term = self._crypto_holding_days(plan, state["acquired"])
                plan.allocations[self].append(
                    self._crypto_allocation_vals(
                        state, qty, parts, holding_days=days, term=term
                    )
                )
            return
        if self.kind in FEES:
            proceeds = quantize_money(self.fair_value, currency)
        else:
            proceeds = quantize_money(self.proceeds, currency)
        values["proceeds"] = float(proceeds)
        gain = proceeds - carrying
        mode, tax_proceeds = self._crypto_tax_mode(plan)
        if mode == "carry":
            values["carry_basis"] = totals["basis"]
        tax_total = ZERO
        shares = []
        given = ZERO
        given_tax = ZERO
        for index, (state, qty, parts) in enumerate(taken):
            last = index == len(taken) - 1
            part = proceeds - given if last else share(proceeds, qty, wanted, currency)
            given += part
            tax_part = None
            if mode == "computed":
                tax_part = (
                    tax_proceeds - given_tax
                    if last
                    else share(tax_proceeds, qty, wanted, currency)
                )
                given_tax += tax_part
            shares.append((state, qty, parts, part, tax_part))
        for state, qty, parts, part, tax_part in shares:
            days, term = self._crypto_holding_days(plan, state["acquired"])
            tax_gain = ZERO
            if mode == "computed":
                tax_gain = tax_part - parts["basis"]
            tax_total += tax_gain
            plan.allocations[self].append(
                self._crypto_allocation_vals(
                    state,
                    qty,
                    parts,
                    holding_days=days,
                    term=term,
                    proceeds=part,
                    book_gain=part - parts["cost"] - parts["adj"],
                    tax_gain=tax_gain,
                    tax_gain_empty=mode == "empty",
                )
            )
        values.update(
            {
                "book_gain": float(gain),
                "tax_gain": float(tax_total),
                "tax_gain_empty": mode == "empty",
            }
        )
        policy = plan.policy
        label = self._crypto_label()
        if totals["cost"]:
            self._crypto_line(
                plan, self.place_id.account_id, -totals["cost"], name=label
            )
        if totals["adj"]:
            self._crypto_line(
                plan, policy.adjustment_account_id, -totals["adj"], name=label
            )
        if self.kind in FEES and proceeds:
            self._crypto_line(
                plan, policy.fee_account_id, proceeds, name=label, linked=False
            )
        if gain > 0:
            self._crypto_line(
                plan, policy.gain_account_id, -gain, name=label, linked=False
            )
        elif gain < 0:
            self._crypto_line(
                plan, policy.loss_account_id, -gain, name=label, linked=False
            )
        if (
            policy.measurement == "revaluation"
            and policy.surplus_transfer == "yes"
            and totals["surplus"]
        ):
            # R31: the surplus of the units sold goes to retained earnings
            self._crypto_line(
                plan,
                policy.surplus_account_id,
                totals["surplus"],
                name=label,
                linked=False,
            )
            self._crypto_line(
                plan,
                policy.retained_account_id,
                -totals["surplus"],
                name=label,
                linked=False,
            )

    def _crypto_allocation_vals(self, state, qty, parts, **extra):
        values = {
            "lot_state": state,
            "quantity_atomic": str(qty),
            "cost_released": float(parts["cost"]),
            "adjustment_released": float(parts["adj"]),
            "surplus_released": float(parts["surplus"]),
            "tax_basis_released": float(parts["basis"]),
        }
        for key, value in extra.items():
            values[key] = float(value) if isinstance(value, Decimal) else value
        return values

    def _crypto_plan_transfer_in(self, plan):
        """R18: each lot taken at the source gives a lot here, with the same
        acquisition time and values; an entry moves the carrying amount only
        between different holding accounts."""
        source = plan.previous
        if source is None or source.kind != "transfer_out":
            raise UserError(
                self.env._("A transfer in is posted with its transfer out.")
            )
        if source._crypto_atomic() != -self._crypto_atomic():
            raise UserError(
                self.env._("Both sides of a transfer have the same quantity.")
            )
        parts_list = plan.values[source].get("transfer_parts", [])
        cost = adj = basis = ZERO
        for state, qty, parts in parts_list:
            plan.new_lots.append(
                {
                    "movement": self,
                    "place": self.place_id,
                    "coin": self.place_id.coin_id,
                    "acquired": state["acquired"],
                    "qty": qty,
                    "cost": parts["cost"],
                    "adj": parts["adj"],
                    "surplus": parts["surplus"],
                    "basis": parts["basis"],
                    "parent": state,
                }
            )
            cost += parts["cost"]
            adj += parts["adj"]
            basis += parts["basis"]
        plan.values[self].update(
            {
                "cost": float(cost),
                "tax_basis": float(basis),
                "carrying_delta": float(cost + adj),
                "cost_delta": float(cost),
                "basis_delta": float(basis),
            }
        )
        if source.place_id.account_id != self.place_id.account_id:
            label = self._crypto_label()
            out_label = source._crypto_label()
            if cost:
                source._crypto_line(
                    plan, source.place_id.account_id, -cost, name=out_label
                )
                self._crypto_line(plan, self.place_id.account_id, cost, name=label)
            if adj:
                account = plan.policy.adjustment_account_id
                source._crypto_line(plan, account, -adj, name=out_label)
                self._crypto_line(plan, account, adj, name=label)

    def _crypto_remeasure_targets(self, plan):
        """Per lot of the place: (state, fair value, target carrying) (R30)."""
        policy = plan.policy
        currency = plan.currency
        price = self.price_id
        coin = self.place_id.coin_id
        lots = self.env["account.crypto.lot"].search(
            [
                ("company_id", "=", plan.company.id),
                ("place_id", "=", self.place_id.id),
                ("state", "=", "open"),
            ]
        )
        result = []
        pct = policy._crypto_selling_costs() or ZERO
        for lot in lots:
            state = plan.lot_state(lot)
            if state["qty"] <= 0:
                continue
            fair = self._crypto_value(
                coin, state["qty"], price, plan.company, self.date
            )
            nrv = quantize_money(
                CONTEXT.multiply(fair, Decimal(1) - CONTEXT.divide(pct, Decimal(100))),
                currency,
            )
            carrying = state["cost"] + state["adj"]
            option = policy.measurement
            if option == "cost_impairment":
                if fair <= carrying:
                    target = fair
                elif policy.impairment_reversal == "yes":
                    target = max(carrying, min(fair, state["cost"]))
                else:
                    target = carrying
            elif option == "inventory_nrv":
                target = min(state["cost"], nrv)
            elif option == "broker_fv_less_costs":
                target = nrv
            elif option in ("fair_value_pl", "revaluation"):
                target = fair
            else:
                target = carrying
            result.append((state, fair, target))
        return result

    def _crypto_plan_remeasurement(self, plan):
        policy = plan.policy
        values = plan.values[self]
        total_fair = total_delta = to_pl_total = to_surplus_total = ZERO
        for state, fair, target in self._crypto_remeasure_targets(plan):
            carrying = state["cost"] + state["adj"]
            delta = target - carrying
            total_fair += fair
            if not delta:
                continue
            to_pl = delta
            to_surplus = ZERO
            if policy.measurement == "revaluation":
                if delta < 0:
                    from_surplus = min(-delta, max(state["surplus"], ZERO))
                    to_surplus = -from_surplus
                    to_pl = delta + from_surplus
                else:
                    pl_part = state["adj"] - state["surplus"]
                    reverse = min(delta, max(-pl_part, ZERO))
                    to_pl = reverse
                    to_surplus = delta - reverse
            state["adj"] += delta
            state["surplus"] += to_surplus
            total_delta += delta
            to_pl_total += to_pl
            to_surplus_total += to_surplus
            days, term = self._crypto_holding_days(plan, state["acquired"])
            plan.allocations[self].append(
                self._crypto_allocation_vals(
                    state,
                    0,
                    {"cost": ZERO, "adj": ZERO, "surplus": ZERO, "basis": ZERO},
                    remeasure_amount=delta,
                    remeasure_pl=to_pl,
                    remeasure_surplus=to_surplus,
                    proceeds=fair,
                    holding_days=days,
                )
            )
        values.update(
            {
                "fair_value": float(total_fair),
                "remeasure_amount": float(total_delta),
                "carrying_delta": float(total_delta),
            }
        )
        if not total_delta:
            return
        label = self._crypto_label()
        self._crypto_line(plan, policy.adjustment_account_id, total_delta, name=label)
        if to_pl_total < 0:
            self._crypto_line(
                plan,
                policy.remeasure_loss_account_id,
                -to_pl_total,
                name=label,
                linked=False,
            )
        elif to_pl_total > 0:
            self._crypto_line(
                plan,
                policy.remeasure_gain_account_id,
                -to_pl_total,
                name=label,
                linked=False,
            )
        if to_surplus_total:
            self._crypto_line(
                plan,
                policy.surplus_account_id,
                -to_surplus_total,
                name=label,
                linked=False,
            )

    # ------------------------------------------------------------------
    # writing
    def _crypto_move_line_vals(self, plan, line):
        currency = line.get("currency") or plan.currency
        balance = quantize_money(line["balance"], plan.currency)
        amount_currency = (
            line["amount_currency"]
            if line.get("amount_currency") is not None
            else balance
        )
        movement = line.get("movement")
        return {
            "account_id": line["account"].id,
            "name": line.get("name") or (movement and movement.name) or "/",
            "partner_id": (line.get("partner") or self.env["res.partner"]).id,
            "balance": float(balance),
            "currency_id": currency.id,
            "amount_currency": float(to_decimal(amount_currency)),
            "crypto_movement_id": movement.id if movement else False,
        }

    def _crypto_apply(self, plan, ref=None):
        Lot = self.env["account.crypto.lot"].sudo()
        Allocation = self.env["account.crypto.lot.allocation"].sudo()
        sequence = self.env["ir.sequence"].sudo()
        for movement in self:
            if movement.name in (False, "/"):
                movement.name = (
                    sequence.next_by_code(
                        "account.crypto.movement", sequence_date=movement.date
                    )
                    or "/"
                )
        move = self.env["account.move"]
        lines = [
            line
            for line in plan.lines
            if not plan.currency.is_zero(float(line["balance"]))
            or line.get("amount_currency")
        ]
        if lines:
            move = move.create(
                {
                    "move_type": "entry",
                    "journal_id": plan.policy.journal_id.id,
                    "company_id": plan.company.id,
                    "date": self[0].date,
                    "ref": ref or ", ".join(self.mapped("name")),
                    "line_ids": [
                        (0, 0, self._crypto_move_line_vals(plan, line))
                        for line in lines
                    ],
                }
            )
            move._post(soft=False)
        snapshot = {}
        for key, state in plan.lots.items():
            before = state["before"]
            after = {k: state[k] for k in ("qty", "cost", "adj", "surplus", "basis")}
            if before == after:
                continue
            snapshot[str(key)] = {
                "qty": before["qty"],
                "cost": str(before["cost"]),
                "adj": str(before["adj"]),
                "surplus": str(before["surplus"]),
                "basis": str(before["basis"]),
                "state": state["record"].state,
            }
            state["record"].sudo().write(self._crypto_lot_write_vals(state))
        for state in plan.new_lots:
            parent = state["parent"]
            lot = Lot.create(
                {
                    "company_id": plan.company.id,
                    "place_id": state["place"].id,
                    "coin_id": state["coin"].id,
                    "acquired_at": state["acquired"],
                    "quantity_atomic": str(state["qty"]),
                    "cost": float(state["cost"]),
                    "tax_basis": float(state["basis"]),
                    "origin_movement_id": state["movement"].id,
                    "parent_id": parent["record"].id if parent else False,
                    **self._crypto_lot_write_vals(state),
                }
            )
            state["record"] = lot
        for movement in self:
            for sequence_number, values in enumerate(plan.allocations[movement]):
                values = dict(values)
                state = values.pop("lot_state")
                Allocation.create(
                    dict(
                        values,
                        movement_id=movement.id,
                        lot_id=state["record"].id,
                        sequence=sequence_number,
                    )
                )
        for index, movement in enumerate(self):
            values = {
                key: value
                for key, value in plan.values[movement].items()
                if key in movement._fields
            }
            values.update(
                {
                    "state": "posted",
                    "move_id": move.id,
                    "policy_id": plan.policy.id,
                }
            )
            if index == 0:
                values["lot_snapshot"] = snapshot
            movement.sudo().write(values)
        for line, record in zip(lines, move.line_ids.sorted("id"), strict=False):
            if line.get("reconcile"):
                (record | line["reconcile"]).reconcile()
        self.place_id.invalidate_recordset(
            ["quantity_atomic", "quantity_display", "carrying_amount"]
        )
        Log = self.env["account.crypto.log"]
        for movement in self:
            Log._crypto_log(
                "movement_posted",
                self.env._(
                    "%(name)s posted: %(label)s.",
                    name=movement.name,
                    label=movement._crypto_label(),
                ),
                record=movement,
                company=plan.company,
                details={"operation": self.env.context.get("crypto_operation") or ""},
            )
        return move

    def _crypto_lot_write_vals(self, state):
        return {
            "remaining_atomic": str(state["qty"]),
            "remaining_cost": float(state["cost"]),
            "remaining_adjustment": float(state["adj"]),
            "remaining_surplus": float(state["surplus"]),
            "remaining_tax_basis": float(state["basis"]),
            "state": "open" if state["qty"] > 0 else "closed",
        }

    def _crypto_post(self, lines=(), picks=None, ref=None):
        """Plan and post the draft movements of ``self`` in one journal
        entry. The public entry point for other modules (receipts,
        conversions)."""
        plan = self._crypto_plan(lines=lines, picks=picks)
        return self._crypto_apply(plan, ref=ref)

    # ------------------------------------------------------------------
    # preview (R34)
    @api.model
    def _crypto_preview_html(self, plans):
        rows = Markup()
        for plan in plans:
            for line in plan.lines:
                balance = quantize_money(line["balance"], plan.currency)
                currency = line.get("currency")
                amount_currency = ""
                if currency and currency != plan.currency:
                    amount_currency = (
                        f"{currency.name} {to_decimal(line['amount_currency']):,.2f}"
                    )
                rows += Markup(
                    "<tr><td>%s</td><td>%s</td><td class='text-end'>%s</td>"
                    "<td class='text-end'>%s</td><td class='text-end'>%s</td></tr>"
                ) % (
                    line["account"].display_name,
                    line.get("name") or "",
                    f"{balance:,.2f}" if balance > 0 else "",
                    f"{-balance:,.2f}" if balance < 0 else "",
                    amount_currency,
                )
        return Markup(
            "<table class='table table-sm o_crypto_preview'><thead><tr>"
            "<th>%s</th><th>%s</th><th class='text-end'>%s</th>"
            "<th class='text-end'>%s</th><th class='text-end'>%s</th></tr></thead>"
            "<tbody>%s</tbody></table>"
        ) % (
            self.env._("Account"),
            self.env._("Label"),
            self.env._("Debit"),
            self.env._("Credit"),
            self.env._("Amount in currency"),
            rows,
        )

    # ------------------------------------------------------------------
    # cancellation (R21)
    def action_cancel(self):
        for movement in self:
            movement._crypto_cancel()
        return True

    def _crypto_cancel(self):
        self.ensure_one()
        if self.state != "posted":
            raise UserError(self.env._("Only a posted movement can be cancelled."))
        group = (
            self
            | self.paired_movement_id
            | self.search([("paired_movement_id", "=", self.id)])
        )
        group = group.filtered(lambda m: m.state == "posted").sorted("id")
        touched = self.env["account.crypto.lot"]
        for movement in group:
            touched |= movement.allocation_ids.lot_id | movement.created_lot_ids
            touched |= touched.browse(
                [int(key) for key in (movement.lot_snapshot or {})]
            )
        later = self.env["account.crypto.lot.allocation"].search(
            [
                ("lot_id", "in", touched.ids),
                ("movement_id", "not in", group.ids),
                ("movement_id.state", "=", "posted"),
                ("movement_id", ">", min(group.ids)),
            ]
        )
        if later:
            raise UserError(
                self.env._(
                    "This movement cannot be cancelled: its lots were already used "
                    "in %s.",
                    ", ".join(sorted(set(later.movement_id.mapped("name")))),
                )
            )
        Lot = self.env["account.crypto.lot"].sudo()
        for movement in group.sorted("id", reverse=True):
            for key, before in (movement.lot_snapshot or {}).items():
                Lot.browse(int(key)).write(
                    {
                        "remaining_atomic": str(before["qty"]),
                        "remaining_cost": float(before["cost"]),
                        "remaining_adjustment": float(before["adj"]),
                        "remaining_surplus": float(before["surplus"]),
                        "remaining_tax_basis": float(before["basis"]),
                        "state": before["state"],
                    }
                )
            movement.created_lot_ids.sudo().write(
                {
                    "remaining_atomic": "0",
                    "remaining_cost": 0.0,
                    "remaining_adjustment": 0.0,
                    "remaining_surplus": 0.0,
                    "remaining_tax_basis": 0.0,
                    "state": "closed",
                }
            )
        moves = group.move_id
        if moves:
            moves._reverse_moves(
                [
                    {
                        "date": move.date,
                        "ref": self.env._("Cancellation of %s", move.name),
                    }
                    for move in moves
                ],
                cancel=True,
            )
        group.sudo().write({"state": "cancelled"})
        group.place_id.invalidate_recordset(
            ["quantity_atomic", "quantity_display", "carrying_amount"]
        )
        for movement in group:
            self.env["account.crypto.log"]._crypto_log(
                "movement_cancelled",
                self.env._("%s cancelled.", movement.name),
                record=movement,
                company=movement.company_id,
            )

    # ------------------------------------------------------------------
    # sub-ledger check (R22)
    @api.model
    def _crypto_check_subledger(self, company):
        """Differences between the sub-ledger and the ledger, as a list of
        dicts (place or account, what, sub-ledger figure, ledger figure)."""
        result = []
        Place = self.env["account.crypto.place"].with_context(active_test=False)
        places = Place.search([("company_id", "=", company.id)])
        quantities = places._crypto_quantities()
        Lot = self.env["account.crypto.lot"]
        lots = Lot.search([("company_id", "=", company.id), ("state", "=", "open")])
        policy = self.env["account.crypto.policy"].search(
            [
                ("company_id", "=", company.id),
                ("state", "in", ("confirmed", "superseded")),
            ],
            order="effective_date desc, id desc",
            limit=1,
        )
        company_pool = policy.lot_pooling == "company"
        for place in places:
            moved = quantities.get(place.id, 0)
            if moved < 0:
                result.append(
                    {
                        "name": place.display_name,
                        "what": self.env._("Negative quantity"),
                        "subledger": place.coin_id._crypto_format(moved),
                        "ledger": "",
                    }
                )
            if company_pool:
                continue
            in_lots = sum(
                int(lot.remaining_atomic or 0) for lot in lots if lot.place_id == place
            )
            if in_lots != moved:
                result.append(
                    {
                        "name": place.display_name,
                        "what": self.env._("Quantity in lots and in movements"),
                        "subledger": place.coin_id._crypto_format(in_lots),
                        "ledger": place.coin_id._crypto_format(moved),
                    }
                )
        if company_pool:
            for coin, coin_places in places.grouped("coin_id").items():
                moved = sum(quantities.get(place.id, 0) for place in coin_places)
                in_lots = sum(
                    int(lot.remaining_atomic or 0)
                    for lot in lots
                    if lot.coin_id == coin
                )
                if moved != in_lots:
                    result.append(
                        {
                            "name": coin.code,
                            "what": self.env._("Quantity in lots and in movements"),
                            "subledger": coin._crypto_format(in_lots),
                            "ledger": coin._crypto_format(moved),
                        }
                    )
        self.env["account.move.line"].flush_model()
        for account, account_places in places.grouped("account_id").items():
            carrying = sum(
                (
                    to_decimal(lot.remaining_cost)
                    + to_decimal(lot.remaining_adjustment)
                    for lot in lots
                    if lot.place_id in account_places
                ),
                ZERO,
            )
            accounts = account | (policy.adjustment_account_id if policy else account)
            lines = self.env["account.move.line"].search(
                [
                    ("crypto_movement_id.place_id", "in", account_places.ids),
                    ("account_id", "in", accounts.ids),
                    ("parent_state", "=", "posted"),
                ]
            )
            ledger = sum((to_decimal(line.balance) for line in lines), ZERO)
            if company.currency_id.compare_amounts(float(carrying), float(ledger)):
                result.append(
                    {
                        "name": account.display_name,
                        "what": self.env._("Carrying amount"),
                        "subledger": f"{quantize_money(carrying, company.currency_id)}",
                        "ledger": f"{quantize_money(ledger, company.currency_id)}",
                    }
                )
        return result

    def _crypto_missing_price_message(self, coin, date):
        return self.env._(
            "The closing price of %(coin)s for %(date)s is missing.",
            coin=coin.code,
            date=format_date(self.env, date, date_format="dd/MM/yyyy"),
        )
