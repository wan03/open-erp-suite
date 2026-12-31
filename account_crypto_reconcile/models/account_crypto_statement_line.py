# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""A row reported by a source, and what a person does with it (spec R81,
R83, R85)."""

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.account_crypto_ledger.models.crypto_tools import (
    format_quantity,
    quantity_to_decimal,
    to_decimal,
)

from .account_crypto_statement_template import LINE_KINDS

MATCH_STATES = [
    ("matched", "Reconciled"),
    ("suggested", "Suggested"),
    ("quantity_differs", "Different quantity"),
    ("missing_in_books", "Missing in the books"),
    ("explained", "Explained"),
]
OPEN_STATES = ("suggested", "quantity_differs", "missing_in_books")
# movement kinds that "Corregir" posts again through one of M1's wizards
CORRECTABLE = {
    "purchase",
    "transfer_in",
    "transfer_out",
    "conversion_out",
    "other_out",
    "network_fee",
    "processor_fee",
    "exchange_fee",
}


class AccountCryptoStatementLine(models.Model):
    _name = "account.crypto.statement.line"
    _description = "Source statement line"
    _order = "time, id"
    _check_company_auto = True

    statement_id = fields.Many2one(
        "account.crypto.statement", required=True, ondelete="cascade", index=True
    )
    statement_state = fields.Selection(related="statement_id.state")
    place_id = fields.Many2one(
        related="statement_id.place_id", store=True, index=True
    )
    company_id = fields.Many2one(related="statement_id.company_id", store=True)
    reference = fields.Char(string="External reference", readonly=True)
    import_key = fields.Char(
        required=True,
        readonly=True,
        index=True,
        copy=False,
        help="What recognises the row when the same file or source is read again.",
    )
    time = fields.Datetime(required=True, readonly=True)
    kind = fields.Selection(LINE_KINDS, required=True, readonly=True)
    coin_id = fields.Many2one(
        "account.crypto.coin", string="Crypto asset", readonly=True
    )
    asset_currency_id = fields.Many2one(
        "res.currency", string="Money", readonly=True
    )
    is_money = fields.Boolean(compute="_compute_is_money", store=True)
    asset_display = fields.Char(string="Asset", compute="_compute_displays")
    quantity_atomic = fields.Char(
        string="Quantity (atomic units)",
        readonly=True,
        help="Signed whole number of the crypto asset's smallest units.",
    )
    quantity_text = fields.Char(
        string="Amount as given",
        readonly=True,
        help="The signed amount as the source gives it, with a decimal point.",
    )
    quantity = fields.Float(
        string="Quantity (display)",
        digits=(36, 18),
        compute="_compute_quantity",
        store=True,
        help="Copy of the quantity for display, search and grouping only.",
    )
    quantity_display = fields.Char(string="Quantity", compute="_compute_displays")
    fee_text = fields.Char(string="Fee", readonly=True)
    order_ref = fields.Char(string="Order reference", readonly=True)
    raw = fields.Json(string="Row as received", readonly=True)
    match_state = fields.Selection(MATCH_STATES, readonly=True, index=True)
    match_by = fields.Selection(
        [
            ("reference", "By reference"),
            ("amount_time", "By amount and time"),
            ("person", "By a person"),
            ("created", "Movement created from the line"),
        ],
        string="Matched",
        readonly=True,
    )
    movement_id = fields.Many2one(
        "account.crypto.movement",
        check_company=True,
        domain="[('place_id', '=', place_id), ('state', '=', 'posted')]",
    )
    movement_quantity_display = fields.Char(
        related="movement_id.quantity_display", string="Quantity in the books"
    )
    candidate_movement_ids = fields.Many2many(
        "account.crypto.movement",
        "account_crypto_statement_line_candidate_rel",
        "line_id",
        "movement_id",
        string="Possible movements",
        readonly=True,
    )
    rejected_movement_ids = fields.Many2many(
        "account.crypto.movement",
        "account_crypto_statement_line_rejected_rel",
        "line_id",
        "movement_id",
        string="Rejected movements",
        readonly=True,
    )
    note = fields.Text(readonly=True)

    # ------------------------------------------------------------------
    @api.depends("asset_currency_id")
    def _compute_is_money(self):
        for line in self:
            line.is_money = bool(line.asset_currency_id)

    @api.depends("quantity_atomic", "quantity_text", "coin_id.decimals")
    def _compute_quantity(self):
        for line in self:
            if line.coin_id:
                line.quantity = float(
                    quantity_to_decimal(line.quantity_atomic, line.coin_id.decimals)
                )
            else:
                line.quantity = float(to_decimal(line.quantity_text or 0))

    @api.depends("quantity_atomic", "quantity_text", "coin_id", "asset_currency_id")
    def _compute_displays(self):
        for line in self:
            if line.coin_id:
                line.asset_display = line.coin_id.code
                quantity = format_quantity(
                    line.quantity_atomic or 0, line.coin_id.decimals
                )
                line.quantity_display = (
                    f"{quantity} {line.coin_id.code}"
                )
            else:
                line.asset_display = line.asset_currency_id.name or ""
                line.quantity_display = (
                    f"{line.quantity_text or ''} {line.asset_currency_id.name or ''}"
                ).strip()

    @api.constrains("movement_id", "candidate_movement_ids")
    def _check_movement(self):
        for line in self.filtered("movement_id"):
            if line.movement_id.place_id != line.place_id:
                raise ValidationError(
                    self.env._(
                        "A line is matched with a movement of its statement's place."
                    )
                )
            if (
                line.candidate_movement_ids
                and line.movement_id not in line.candidate_movement_ids
            ):
                raise ValidationError(
                    self.env._(
                        "The reference %(ref)s is on several movements: choose one "
                        "of %(names)s.",
                        ref=line.reference or line.order_ref,
                        names=", ".join(line.candidate_movement_ids.mapped("name")),
                    )
                )

    def write(self, vals):
        if "movement_id" in vals and not self.env.context.get("crypto_matching"):
            for line in self:
                line._crypto_check_open()
                if line.match_state != "suggested":
                    raise UserError(
                        self.env._(
                            "Only a suggested line takes another movement; use the "
                            "line's buttons otherwise."
                        )
                    )
        return super().write(vals)

    # ------------------------------------------------------------------
    # helpers
    def _crypto_atomic(self):
        self.ensure_one()
        return int(self.quantity_atomic or 0)

    def _crypto_check_manager(self):
        if self.env.su:
            return
        if not self.env.user.has_group("account_crypto_ledger.group_crypto_manager"):
            raise UserError(
                self.env._("Only crypto treasury managers reconcile statements.")
            )

    def _crypto_check_open(self):
        self._crypto_check_manager()
        for line in self:
            if line.statement_id.state != "draft":
                raise UserError(
                    self.env._(
                        "The statement %s is reconciled; set it back to draft first.",
                        line.statement_id.name,
                    )
                )
            if line.is_money:
                raise UserError(
                    self.env._("Money lines are totalled, not matched.")
                )

    def _crypto_set(self, **vals):
        """Write matching results (the only writes matching does)."""
        return self.with_context(crypto_matching=True).sudo().write(vals)

    def _crypto_log(self, summary):
        Log = self.env["account.crypto.log"]
        for line in self:
            Log._crypto_log(
                "reconciliation",
                summary(line),
                record=line,
                company=line.company_id,
                details={
                    "statement": line.statement_id.name,
                    "reference": line.reference,
                    "state": line.match_state,
                    "movement": line.movement_id.name,
                    "note": line.note,
                },
            )

    # ------------------------------------------------------------------
    # actions (R85)
    def action_confirm(self):
        """A person accepts the suggested movement."""
        self._crypto_check_open()
        for line in self:
            if line.match_state != "suggested":
                raise UserError(self.env._("Only a suggested line can be confirmed."))
            if not line.movement_id:
                raise UserError(
                    self.env._(
                        "Choose the movement of this line before confirming it."
                    )
                )
            exact = line._crypto_atomic() == line.movement_id._crypto_atomic()
            line._crypto_set(
                match_state="matched" if exact else "quantity_differs",
                match_by="person",
            )
        self._crypto_log(
            lambda line: self.env._(
                "Line %(ref)s of %(statement)s confirmed with %(movement)s.",
                ref=line.reference or line.quantity_display,
                statement=line.statement_id.name,
                movement=line.movement_id.name,
            )
        )
        self.statement_id._crypto_refresh_gaps()
        return True

    def action_reject(self):
        """A person refuses the suggested movement; it is not suggested
        again for this line."""
        self._crypto_check_open()
        for line in self:
            if line.match_state != "suggested":
                raise UserError(self.env._("Only a suggested line can be rejected."))
            line._crypto_set(
                rejected_movement_ids=[
                    fields.Command.link(movement.id)
                    for movement in line.movement_id | line.candidate_movement_ids
                ],
                movement_id=False,
                candidate_movement_ids=[fields.Command.clear()],
                match_state="missing_in_books",
                match_by=False,
            )
        self._crypto_log(
            lambda line: self.env._(
                "Suggestion for line %(ref)s of %(statement)s rejected.",
                ref=line.reference or line.quantity_display,
                statement=line.statement_id.name,
            )
        )
        self.statement_id._crypto_refresh_gaps()
        return True

    def action_explain(self):
        self.ensure_one()
        self._crypto_check_open()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Explain"),
            "res_model": "account.crypto.statement.explain.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"active_id": self.id, "active_model": self._name},
        }

    def _crypto_explain(self, note):
        """R85: the line stays as it is in the books, with a note."""
        self._crypto_check_open()
        note = (note or "").strip()
        if not note:
            raise UserError(self.env._("An explanation needs a note."))
        for line in self:
            if line.match_state not in ("missing_in_books", "quantity_differs"):
                raise UserError(
                    self.env._(
                        "Only a line missing in the books or with a different "
                        "quantity is explained."
                    )
                )
            line._crypto_set(match_state="explained", note=note)
        self._crypto_log(
            lambda line: self.env._(
                "Line %(ref)s of %(statement)s explained: %(note)s",
                ref=line.reference or line.quantity_display,
                statement=line.statement_id.name,
                note=line.note,
            )
        )
        return True

    # ------------------------------------------------------------------
    # creating the missing movement (R85)
    def _crypto_wizard_action(self, model, title, **defaults):
        self.ensure_one()
        context = {
            "crypto_statement_line_id": self.id,
            "default_time": self.time,
        }
        context.update(
            {f"default_{key}": value for key, value in defaults.items() if value}
        )
        if "place_id" not in defaults:
            context.pop("default_place_id", None)
        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": model,
            "view_mode": "form",
            "target": "new",
            "context": context,
        }

    def _crypto_abs_quantity_text(self, atomic=None):
        atomic = abs(self._crypto_atomic() if atomic is None else atomic)
        return format_quantity(atomic, self.coin_id.decimals)

    def action_create_movement(self):
        """Open the wizard that fits the line's kind, prefilled."""
        self.ensure_one()
        self._crypto_check_open()
        if self.match_state != "missing_in_books":
            raise UserError(
                self.env._(
                    "A movement is created only for a line missing in the books."
                )
            )
        _ = self.env._
        atomic = self._crypto_atomic()
        quantity = self._crypto_abs_quantity_text()
        if self.kind == "receipt":
            return self._crypto_action_receipt()
        if self.kind == "fee":
            fee = atomic or -self.coin_id._crypto_parse(self.fee_text or "0")
            return self._crypto_wizard_action(
                "account.crypto.exchange.fee.wizard",
                _("Record exchange fee"),
                place_id=self.place_id.id,
                quantity_text=self._crypto_abs_quantity_text(fee),
            )
        if self.kind == "trade":
            if atomic < 0:
                return self._crypto_wizard_action(
                    "account.crypto.sale.wizard",
                    _("Record manual sale"),
                    place_id=self.place_id.id,
                    quantity_text=quantity,
                )
            return self.action_create_purchase()
        if self.kind == "other" and atomic < 0:
            return self._crypto_wizard_action(
                "account.crypto.other.out.wizard",
                _("Record other out"),
                place_id=self.place_id.id,
                quantity_text=quantity,
                reason=self.reference,
            )
        # deposits, withdrawals, transfers and other ins: a transfer between
        # the company's own places, from or to a place the user picks
        if atomic < 0:
            return self._crypto_wizard_action(
                "account.crypto.transfer.wizard",
                _("Record transfer"),
                place_id=self.place_id.id,
                quantity_text=quantity,
            )
        return self._crypto_wizard_action(
            "account.crypto.transfer.wizard",
            _("Record transfer"),
            destination_id=self.place_id.id,
            quantity_text=quantity,
        )

    def action_create_purchase(self):
        """R85: a deposit may also be coins bought with money."""
        self.ensure_one()
        self._crypto_check_open()
        if self.match_state != "missing_in_books" or self._crypto_atomic() <= 0:
            raise UserError(
                self.env._(
                    "A purchase is recorded only for an incoming line missing in "
                    "the books."
                )
            )
        return self._crypto_wizard_action(
            "account.crypto.purchase.wizard",
            self.env._("Record purchase"),
            place_id=self.place_id.id,
            quantity_text=self._crypto_abs_quantity_text(),
        )

    def _crypto_action_receipt(self):
        """R85: a receipt comes from a payment transaction. When the payment
        module is installed, the transaction with the line's reference is
        opened so that its receipt can be retried there; otherwise the user
        is told what to do."""
        refs = [ref for ref in (self.reference, self.order_ref) if ref]
        refs += [
            str(value)
            for key, value in (self.raw or {}).items()
            if key in ("invoice", "invoiceId", "prepayId") and value
        ]
        if refs and "payment.transaction" in self.env:
            transaction = (
                self.env["payment.transaction"]
                .sudo()
                .search(
                    [
                        ("provider_reference", "in", refs),
                        ("company_id", "=", self.company_id.id),
                    ],
                    limit=1,
                )
            )
            if transaction:
                return {
                    "type": "ir.actions.act_window",
                    "name": self.env._("Payment transaction"),
                    "res_model": "payment.transaction",
                    "res_id": transaction.id,
                    "view_mode": "form",
                }
        raise UserError(
            self.env._(
                "No payment transaction has the reference %s. Record the receipt "
                "from its payment, or explain the line.",
                self.reference or self.order_ref or self.quantity_display,
            )
        )

    def _crypto_link_created(self, movements):
        """After a wizard opened from this line posted: match the line with
        the new movement of its place."""
        self.ensure_one()
        here = movements.filtered(lambda m: m.place_id == self.place_id)
        sign = 1 if self._crypto_atomic() >= 0 else -1
        same_sign = here.filtered(lambda m: m._crypto_atomic() * sign > 0)
        movement = (same_sign or here)[:1]
        if len(same_sign) > 1:
            exact = same_sign.filtered(
                lambda m: m._crypto_atomic() == self._crypto_atomic()
            )
            movement = exact[:1] or same_sign.sorted(
                lambda m: abs(m._crypto_atomic()), reverse=True
            )[:1]
        if not movement:
            return
        exact = movement._crypto_atomic() == self._crypto_atomic()
        self._crypto_set(
            movement_id=movement.id,
            match_state="matched" if exact else "quantity_differs",
            match_by="created",
            candidate_movement_ids=[fields.Command.clear()],
        )
        self._crypto_log(
            lambda line: self.env._(
                "%(movement)s posted from line %(ref)s of %(statement)s.",
                movement=line.movement_id.name,
                ref=line.reference or line.quantity_display,
                statement=line.statement_id.name,
            )
        )
        self.statement_id._crypto_refresh_gaps()

    # ------------------------------------------------------------------
    # correcting a movement (R85, R21)
    def action_correct(self):
        """Open the wizard that posts the movement again with the source's
        quantity. Posting it cancels the old movement first, in the same
        transaction, when R21 allows; nothing changes before that."""
        self.ensure_one()
        self._crypto_check_open()
        movement = self.movement_id
        if self.match_state != "quantity_differs" or not movement:
            raise UserError(
                self.env._("Only a line with a different quantity is corrected.")
            )
        kinds = dict(movement._fields["kind"]._description_selection(self.env))
        if movement.kind not in CORRECTABLE or (
            movement.kind == "conversion_out" and not movement.target_currency_id
        ):
            raise UserError(
                self.env._(
                    "A movement of kind «%s» is not posted again from a statement: "
                    "cancel it and record it again from where it came from, or "
                    "explain the difference.",
                    kinds.get(movement.kind, movement.kind),
                )
            )
        movement._crypto_check_cancellable()
        action = self._crypto_correct_action(movement)
        action["context"]["crypto_correct_movement_id"] = movement.id
        action["context"]["default_time"] = movement.time
        return action

    def _crypto_correct_action(self, movement):
        _ = self.env._
        quantity = self._crypto_abs_quantity_text()
        counterpart = movement.move_id.line_ids.filtered(
            lambda aml: aml.crypto_movement_id != movement
        )
        price = movement.price_id.id
        if movement.kind == "purchase":
            journal = self._crypto_money_journal(counterpart)
            amount = abs(
                sum(
                    counterpart.mapped(
                        "amount_currency"
                        if journal.currency_id
                        and journal.currency_id != self.company_id.currency_id
                        else "balance"
                    )
                )
            )
            return self._crypto_wizard_action(
                "account.crypto.purchase.wizard",
                _("Record purchase"),
                place_id=movement.place_id.id,
                quantity_text=quantity,
                journal_id=journal.id,
                amount=amount,
            )
        if movement.kind in ("transfer_out", "transfer_in"):
            outgoing = movement if movement.kind == "transfer_out" else (
                movement.paired_movement_id
            )
            incoming = outgoing.paired_movement_id
            return self._crypto_wizard_action(
                "account.crypto.transfer.wizard",
                _("Record transfer"),
                place_id=outgoing.place_id.id,
                destination_id=incoming.place_id.id,
                quantity_text=quantity,
                fee_text=outgoing.fee_quantity_atomic
                and format_quantity(
                    outgoing.fee_quantity_atomic, outgoing.coin_id.decimals
                ),
                price_id=price,
            )
        if movement.kind == "conversion_out":
            journal = self._crypto_money_journal(counterpart)
            return self._crypto_wizard_action(
                "account.crypto.sale.wizard",
                _("Record manual sale"),
                place_id=movement.place_id.id,
                quantity_text=quantity,
                journal_id=journal.id,
            )
        if movement.kind == "other_out":
            return self._crypto_wizard_action(
                "account.crypto.other.out.wizard",
                _("Record other out"),
                place_id=movement.place_id.id,
                quantity_text=quantity,
                account_id=counterpart[:1].account_id.id,
                price_id=price,
                reason=(movement.external_refs or {}).get("note"),
            )
        return self._crypto_wizard_action(
            "account.crypto.exchange.fee.wizard",
            _("Record exchange fee"),
            place_id=movement.place_id.id,
            quantity_text=quantity,
            fee_kind=movement.kind,
            price_id=price,
        )

    def _crypto_money_journal(self, counterpart):
        accounts = counterpart.account_id
        return self.env["account.journal"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("type", "in", ("bank", "cash")),
                ("default_account_id", "in", accounts.ids),
            ],
            limit=1,
        )
