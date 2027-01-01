# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Statements of a source for a place and a period, and the matching of
their lines with movements (spec R80-R86).

Reconciling never changes a posted movement or a journal entry by itself:
matching writes only on statement lines; closing a statement sets the
movements' reconciliation state, nothing else.
"""

import hashlib
import json
from collections import defaultdict
from datetime import datetime, timedelta

import pytz
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.account_crypto_ledger.models.crypto_tools import (
    decimal_text,
    format_quantity,
    parse_quantity,
    to_decimal,
)

from .account_crypto_statement_line import OPEN_STATES
from .account_crypto_statement_template import LINE_KINDS, RowError

SOURCES = [
    ("btcpay", "BTCPay Server"),
    ("binance_pay", "Binance Pay"),
    ("exchange", "Exchange"),
    ("file", "File"),
]
MATCH_WINDOW = timedelta(hours=48)
# keys of a movement's external references that are not references
NOT_REFERENCES = ("note",)


class AccountCryptoStatement(models.Model):
    _name = "account.crypto.statement"
    _description = "Source statement"
    _inherit = ["mail.thread"]
    _order = "date_to desc, id desc"
    _check_company_auto = True

    name = fields.Char(string="Reference", default="/", readonly=True, copy=False)
    place_id = fields.Many2one(
        "account.crypto.place",
        required=True,
        index=True,
        tracking=True,
        domain="[('company_id', 'in', allowed_company_ids)]",
    )
    company_id = fields.Many2one(
        related="place_id.company_id", store=True, index=True, precompute=True
    )
    coin_id = fields.Many2one(related="place_id.coin_id")
    source = fields.Selection(SOURCES, required=True, default="file", tracking=True)
    date_from = fields.Datetime(string="From", required=True, tracking=True)
    date_to = fields.Datetime(string="To", required=True, tracking=True)
    template_id = fields.Many2one(
        "account.crypto.statement.template",
        string="Last column template",
        readonly=True,
        check_company=True,
    )
    line_ids = fields.One2many("account.crypto.statement.line", "statement_id")
    coin_line_ids = fields.One2many(
        "account.crypto.statement.line",
        "statement_id",
        domain=[("is_money", "=", False)],
        string="Lines",
    )
    money_line_ids = fields.One2many(
        "account.crypto.statement.line",
        "statement_id",
        domain=[("is_money", "=", True)],
        string="Money lines",
    )
    gap_ids = fields.One2many(
        "account.crypto.statement.gap", "statement_id", string="Missing in the source"
    )
    money_ids = fields.One2many(
        "account.crypto.statement.money", "statement_id", string="Money balances"
    )
    reported_balance_text = fields.Char(
        string="Balance reported by the source",
        tracking=True,
        help="Quantity of the crypto asset the source reports at the end of the "
        "period, in units (for example 0.00050000).",
    )
    reported_balance_display = fields.Char(
        string="Source balance", compute="_compute_balance"
    )
    books_balance_display = fields.Char(
        string="Sub-ledger quantity at the end", compute="_compute_balance"
    )
    balance_difference_display = fields.Char(
        string="Difference (books − source)", compute="_compute_balance"
    )
    balance_differs = fields.Boolean(compute="_compute_balance")
    balance_note = fields.Text(string="Explanation of the balance difference")
    state = fields.Selection(
        [("draft", "Draft"), ("done", "Reconciled")],
        required=True,
        default="draft",
        readonly=True,
        tracking=True,
    )
    line_count = fields.Integer(compute="_compute_counts")
    open_count = fields.Integer(string="Lines to review", compute="_compute_counts")
    gap_open_count = fields.Integer(
        string="Movements to note", compute="_compute_counts"
    )

    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        statements = super().create(vals_list)
        for statement in statements:
            if statement.name == "/":
                statement.name = (
                    self.env["ir.sequence"]
                    .with_company(statement.company_id)
                    .next_by_code("account.crypto.statement")
                    or "/"
                )
        statements._crypto_refresh_gaps()
        return statements

    def write(self, vals):
        if "place_id" in vals and any(
            statement.line_ids and statement.place_id.id != vals["place_id"]
            for statement in self
        ):
            raise UserError(
                self.env._("The place of a statement with lines cannot change.")
            )
        result = super().write(vals)
        if {"place_id", "date_from", "date_to"} & set(vals):
            for statement in self.filtered(lambda s: s.state == "draft"):
                statement._crypto_match()
        return result

    @api.constrains("date_from", "date_to")
    def _check_period(self):
        for statement in self:
            if statement.date_from > statement.date_to:
                raise ValidationError(
                    self.env._("The period of a statement ends after it starts.")
                )

    @api.constrains("reported_balance_text", "place_id")
    def _check_reported_balance(self):
        for statement in self.filtered("reported_balance_text"):
            statement._crypto_reported_atomic()

    @api.ondelete(at_uninstall=False)
    def _unlink_if_draft(self):
        if any(statement.state == "done" for statement in self):
            raise UserError(self.env._("A reconciled statement cannot be deleted."))

    def _crypto_reported_atomic(self):
        self.ensure_one()
        if not self.reported_balance_text:
            return None
        return self.coin_id._crypto_parse(self.reported_balance_text)

    @api.depends(
        "reported_balance_text",
        "place_id",
        "date_to",
        "place_id.movement_ids.state",
        "place_id.movement_ids.quantity_atomic",
    )
    def _compute_balance(self):
        for statement in self:
            coin = statement.coin_id
            if not coin or not statement.date_to:
                statement.reported_balance_display = False
                statement.books_balance_display = False
                statement.balance_difference_display = False
                statement.balance_differs = False
                continue
            books = statement._crypto_books_quantity()
            statement.books_balance_display = (
                f"{format_quantity(books, coin.decimals)} {coin.code}"
            )
            try:
                reported = statement._crypto_reported_atomic()
            except ValidationError:
                reported = None
            if reported is None:
                statement.reported_balance_display = False
                statement.balance_difference_display = False
                statement.balance_differs = False
                continue
            statement.reported_balance_display = (
                f"{format_quantity(reported, coin.decimals)} {coin.code}"
            )
            statement.balance_difference_display = (
                f"{format_quantity(books - reported, coin.decimals)} {coin.code}"
            )
            statement.balance_differs = books != reported

    def _crypto_books_quantity(self):
        """Exact sub-ledger quantity of the place at the end of the period,
        from the posted movements' atomic text (never the float mirror)."""
        self.ensure_one()
        if not self.place_id.id or not self.date_to:
            return 0
        self.env["account.crypto.movement"].flush_model(
            ["place_id", "quantity_atomic", "state", "time"]
        )
        self.env.cr.execute(
            """
            SELECT COALESCE(SUM(quantity_atomic::numeric), 0)
              FROM account_crypto_movement
             WHERE place_id = %s AND state = 'posted' AND time <= %s
            """,
            [self.place_id.id, self.date_to],
        )
        return int(self.env.cr.fetchone()[0])

    @api.depends("line_ids.match_state", "gap_ids.note")
    def _compute_counts(self):
        for statement in self:
            statement.line_count = len(statement.line_ids)
            statement.open_count = len(
                statement.line_ids.filtered(
                    lambda line: line.match_state in OPEN_STATES
                )
            )
            statement.gap_open_count = len(
                statement.gap_ids.filtered(lambda gap: not (gap.note or "").strip())
            )

    # ------------------------------------------------------------------
    # checks
    def _crypto_check_draft(self):
        for statement in self:
            if statement.state != "draft":
                raise UserError(
                    self.env._(
                        "The statement %s is reconciled; set it back to draft first.",
                        statement.name,
                    )
                )

    def _crypto_check_manager(self):
        self.env["account.crypto.statement.line"]._crypto_check_manager()

    # ------------------------------------------------------------------
    # getting lines (R82)
    def action_open_import(self):
        self.ensure_one()
        self._crypto_check_manager()
        self._crypto_check_draft()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Import file"),
            "res_model": "account.crypto.statement.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"active_id": self.id, "active_model": self._name},
        }

    def _crypto_import_file(self, content, template):
        """Read a CSV file with a column template and add its rows."""
        self.ensure_one()
        self._crypto_check_manager()
        self._crypto_check_draft()
        rows = []
        errors = []
        for number, header, values in template._crypto_read_rows(content):
            try:
                rows.append((number, template._crypto_parse_row(header, values)))
            except RowError as error:
                errors.append((number, str(error)))
        report = self._crypto_add_rows(rows, errors)
        self.sudo().template_id = template
        self._crypto_post_report(report, origin=template.name)
        return report

    def action_fetch(self):
        """R82: rows from the place's source, through M1's hook."""
        self.ensure_one()
        self._crypto_check_manager()
        self._crypto_check_draft()
        result = self.place_id._crypto_source_rows(self.date_from, self.date_to)
        if result is None:
            raise UserError(
                self.env._(
                    "The place %s has no source to get rows from; import a file "
                    "instead.",
                    self.place_id.display_name,
                )
            )
        if isinstance(result, dict):
            source_rows = result.get("rows") or []
            balance = result.get("balance")
            money = result.get("money_balances") or {}
        else:
            source_rows, balance, money = result, None, {}
        rows = []
        errors = []
        for number, row in enumerate(source_rows, start=1):
            try:
                rows.append((number, self._crypto_source_row(row)))
            except RowError as error:
                errors.append((number, str(error)))
        report = self._crypto_add_rows(rows, errors)
        if balance not in (None, False, ""):
            coin = self.coin_id
            try:
                atomic = coin._crypto_parse(decimal_text(balance))
            except (ValueError, ValidationError):
                report["errors"].append(
                    (0, self.env._("balance %s is not valid.", balance))
                )
            else:
                self.reported_balance_text = coin._crypto_format(atomic)
        for code, amount in money.items():
            currency = self._crypto_currency(code)
            if currency:
                self._crypto_money_row(currency).reported_text = decimal_text(amount)
        self._crypto_post_report(
            report,
            origin=dict(self._fields["source"]._description_selection(self.env)).get(
                self.source
            ),
        )
        return self._crypto_report_action(report)

    def _crypto_source_row(self, row):
        """A row of the hook as the dict ``_crypto_add_rows`` takes.

        The hook ``account.crypto.place._crypto_source_rows(since, until)``
        returns ``None`` (no source), a list of rows, or a dict with
        ``rows``, ``balance`` (coin units, text) and ``money_balances``
        (``{currency code: amount text}``). A row is a dict with
        ``reference``, ``time`` (datetime in UTC, Unix seconds or ISO 8601
        text), ``kind`` (one of the line kinds), ``asset`` (coin or currency
        code; default the place's coin), ``quantity`` (signed, in units, as
        text), ``fee``, ``order_ref`` and ``raw`` (the row as received).
        """
        if not isinstance(row, dict):
            raise RowError(self.env._("the row is not a set of named values."))
        kind = row.get("kind")
        if kind not in dict(LINE_KINDS):
            raise RowError(self.env._("the kind «%s» is not known.", kind))
        quantity = row.get("quantity")
        if quantity in (None, False, ""):
            raise RowError(
                self.env._("the row %s has no quantity.", row.get("reference") or "")
            )
        try:
            quantity = decimal_text(to_decimal(str(quantity)))
            fee = decimal_text(to_decimal(str(row.get("fee") or "0")))
        except ValueError as error:
            raise RowError(
                self.env._("%s is not a number.", row.get("quantity"))
            ) from error
        raw = row.get("raw") or {key: row[key] for key in row if key != "time"}
        return {
            "reference": str(row.get("reference") or "").strip(),
            "time": self._crypto_source_time(row.get("time"), row.get("reference")),
            "kind": kind,
            "asset": str(row.get("asset") or ""),
            "quantity": quantity,
            "fee": fee,
            "order_ref": str(row.get("order_ref") or "").strip(),
            "raw": json.loads(json.dumps(raw, default=str)),
        }

    def _crypto_source_time(self, value, reference):
        if isinstance(value, datetime):
            if value.tzinfo is not None:
                value = value.astimezone(pytz.utc).replace(tzinfo=None)
            return value
        if isinstance(value, int | float) and not isinstance(value, bool):
            return datetime.fromtimestamp(value, pytz.utc).replace(tzinfo=None)
        if isinstance(value, str) and value:
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                parsed = None
            if parsed:
                return self._crypto_source_time(parsed, reference)
        raise RowError(
            self.env._(
                "the row %(ref)s has no valid time (%(value)s).",
                ref=reference or "",
                value=value,
            )
        )

    def _crypto_currency(self, code):
        if not code:
            return self.env["res.currency"]
        return (
            self.env["res.currency"]
            .with_context(active_test=False)
            .search([("name", "=", code.strip().upper())], limit=1)
        )

    def _crypto_add_rows(self, rows, errors):
        """Add rows (number, dict) to the statement: resolve the asset, read
        the quantity exactly, skip what was already imported for the place
        and what is outside the period or of another crypto asset, then
        match. Returns a report."""
        self.ensure_one()
        coin = self.coin_id
        Coin = self.env["account.crypto.coin"].with_context(active_test=False)
        report = {
            "created": 0,
            "duplicates": 0,
            "outside": 0,
            "other_assets": 0,
            "errors": list(errors),
        }
        prepared = []
        occurrences = defaultdict(int)
        for number, row in rows:
            try:
                values = self._crypto_line_values(row, coin, Coin)
            except RowError as error:
                report["errors"].append((number, str(error)))
                continue
            if values is None:
                report["other_assets"] += 1
                continue
            if not self.date_from <= values["time"] <= self.date_to:
                report["outside"] += 1
                continue
            if values["reference"]:
                key = f"ref:{values['reference']}"
            else:
                digest = hashlib.sha256(
                    "|".join(
                        [
                            values["time"].isoformat(),
                            values["kind"],
                            row.get("asset") or "",
                            row["quantity"],
                            row["fee"],
                            values["order_ref"] or "",
                        ]
                    ).encode()
                ).hexdigest()[:32]
                occurrences[digest] += 1
                key = f"row:{digest}:{occurrences[digest]}"
            values["import_key"] = key
            prepared.append(values)
        keys = [values["import_key"] for values in prepared]
        existing = set(
            self.env["account.crypto.statement.line"]
            .sudo()
            .search([("place_id", "=", self.place_id.id), ("import_key", "in", keys)])
            .mapped("import_key")
        )
        to_create = []
        for values in prepared:
            if values["import_key"] in existing:
                report["duplicates"] += 1
                continue
            existing.add(values["import_key"])
            to_create.append(dict(values, statement_id=self.id))
        report["errors"].sort()
        if to_create:
            self.env["account.crypto.statement.line"].create(to_create)
            report["created"] = len(to_create)
        self._crypto_match()
        return report

    def _crypto_line_values(self, row, coin, Coin):
        """Line values of a row, or None for a row of another crypto
        asset."""
        asset = (row.get("asset") or "").strip()
        values = {
            "reference": row["reference"] or False,
            "time": row["time"],
            "kind": row["kind"],
            "order_ref": row["order_ref"] or False,
            "raw": row.get("raw") or {},
            "quantity_text": row["quantity"],
            "fee_text": row["fee"],
        }
        if not asset or asset.upper() == coin.code:
            try:
                atomic = parse_quantity(row["quantity"], coin.decimals)
                parse_quantity(row["fee"], coin.decimals)
            except ValueError as error:
                raise RowError(
                    self.env._(
                        "%(qty)s or its fee %(fee)s is not a quantity of %(coin)s "
                        "(at most %(dec)s decimals).",
                        qty=self._crypto_shown(row, "amount"),
                        fee=self._crypto_shown(row, "fee"),
                        coin=coin.code,
                        dec=coin.decimals,
                    )
                ) from error
            values.update({"coin_id": coin.id, "quantity_atomic": str(atomic)})
            return values
        currency = self._crypto_currency(asset)
        if currency:
            values["asset_currency_id"] = currency.id
            return values
        if Coin.search_count([("code", "=", asset.upper())]):
            return None
        raise RowError(
            self.env._(
                "the asset «%(asset)s» is neither %(coin)s, another crypto asset nor "
                "a currency.",
                asset=asset,
                coin=coin.code,
            )
        )

    @staticmethod
    def _crypto_shown(row, role):
        """The value as the file wrote it, for messages."""
        return row.get(f"{role}_shown") or row.get(
            "quantity" if role == "amount" else "fee"
        )

    def _crypto_post_report(self, report, origin):
        body = Markup("<p>%s</p>") % self.env._(
            "%(origin)s: %(created)s lines added, %(duplicates)s already imported, "
            "%(outside)s outside the period, %(other)s of another crypto asset, "
            "%(errors)s refused.",
            origin=origin or "",
            created=report["created"],
            duplicates=report["duplicates"],
            outside=report["outside"],
            other=report["other_assets"],
            errors=len(report["errors"]),
        )
        if report["errors"]:
            items = Markup().join(
                Markup("<li>%s</li>")
                % self.env._("Row %(row)s: %(error)s", row=row, error=error)
                for row, error in report["errors"]
            )
            body += Markup("<ul>%s</ul>") % items
        self.sudo().message_post(body=body)

    def _crypto_report_action(self, report):
        message = self.env._(
            "%(created)s lines added, %(duplicates)s already imported, %(outside)s "
            "outside the period, %(other)s of another crypto asset, %(errors)s "
            "refused.",
            created=report["created"],
            duplicates=report["duplicates"],
            outside=report["outside"],
            other=report["other_assets"],
            errors=len(report["errors"]),
        )
        if report["errors"]:
            message += "\n" + "\n".join(
                self.env._("Row %(row)s: %(error)s", row=row, error=error)
                for row, error in report["errors"][:20]
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Statement %s", self.name),
                "message": message,
                "type": "warning" if report["errors"] else "success",
                "sticky": bool(report["errors"]),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    # ------------------------------------------------------------------
    # matching (R83)
    def action_match(self):
        self._crypto_check_manager()
        self._crypto_check_draft()
        for statement in self:
            statement._crypto_match()
        return True

    def _crypto_movement_refs(self):
        """{reference: movements} for the posted movements of the place
        whose external references contain a reference of a line."""
        self.ensure_one()
        refs = set()
        for line in self.coin_line_ids:
            refs.update(ref for ref in (line.reference, line.order_ref) if ref)
        if not refs:
            return {}
        Movement = self.env["account.crypto.movement"]
        Movement.flush_model(["place_id", "state", "external_refs"])
        self.env.cr.execute(
            """
            SELECT m.id, kv.value
              FROM account_crypto_movement m,
                   LATERAL jsonb_each_text(
                       CASE WHEN jsonb_typeof(m.external_refs::jsonb) = 'object'
                            THEN m.external_refs::jsonb ELSE '{}'::jsonb END
                   ) kv
             WHERE m.place_id = %s
               AND m.state = 'posted'
               AND kv.key NOT IN %s
               AND kv.value IN %s
            """,
            [self.place_id.id, NOT_REFERENCES, tuple(refs)],
        )
        found = defaultdict(set)
        for movement_id, value in self.env.cr.fetchall():
            found[value].add(movement_id)
        return {ref: Movement.browse(sorted(ids)) for ref, ids in found.items()}

    def _crypto_taken_movements(self, lines):
        """Movements already matched (or proposed) by a line outside
        ``lines``, in any statement."""
        others = (
            self.env["account.crypto.statement.line"]
            .sudo()
            .search(
                [
                    ("place_id", "=", self.place_id.id),
                    ("movement_id", "!=", False),
                    ("match_state", "in", ("matched", "suggested", "quantity_differs")),
                    ("id", "not in", lines.ids),
                ]
            )
        )
        return set(others.movement_id.ids)

    def _crypto_match(self):
        """Match the lines that no person has decided on yet: by reference,
        then by amount and time, otherwise "missing in the books"."""
        self.ensure_one()
        lines = self.coin_line_ids.filtered(
            lambda line: line.match_state != "explained"
            and line.match_by not in ("person", "created")
        )
        if lines:
            taken = self._crypto_taken_movements(lines)
            by_ref = self._crypto_movement_refs()
            pending = self.env["account.crypto.statement.line"]
            # 1. by reference; the fills of one order as a group
            groups = defaultdict(lambda: self.env["account.crypto.statement.line"])
            for line in lines:
                if line.kind == "trade" and line.order_ref:
                    groups[line.order_ref] |= line
                elif line.reference:
                    groups[line.reference] |= line
                else:
                    pending |= line
            for ref, group in groups.items():
                candidates = by_ref.get(ref)
                if not candidates and len(group) == 1 and group.order_ref:
                    candidates = by_ref.get(group.reference)
                if not candidates:
                    pending |= group
                    continue
                total = sum(line._crypto_atomic() for line in group)
                if len(candidates) == 1:
                    group._crypto_set(
                        movement_id=candidates.id,
                        match_state=(
                            "matched"
                            if candidates._crypto_atomic() == total
                            else "quantity_differs"
                        ),
                        match_by="reference",
                        candidate_movement_ids=[fields.Command.clear()],
                        note=False,
                    )
                    taken.add(candidates.id)
                    continue
                # the reference is on several movements: a person chooses
                equal = candidates.filtered(lambda m, t=total: m._crypto_atomic() == t)
                group._crypto_set(
                    candidate_movement_ids=[fields.Command.set(candidates.ids)],
                    movement_id=equal.id if len(equal) == 1 else False,
                    match_state="suggested",
                    match_by="reference",
                    note=self.env._(
                        "The reference %(ref)s is on several movements: %(names)s.",
                        ref=ref,
                        names=", ".join(candidates.mapped("name")),
                    ),
                )
                taken.update(candidates.ids)
            # 2. by amount and time
            self._crypto_match_amount_time(pending, taken)
        self._crypto_refresh_gaps()
        self._crypto_refresh_money()

    def _crypto_match_amount_time(self, lines, taken):
        if not lines:
            return
        start = min(lines.mapped("time")) - MATCH_WINDOW
        end = max(lines.mapped("time")) + MATCH_WINDOW
        movements = self.env["account.crypto.movement"].search(
            [
                ("place_id", "=", self.place_id.id),
                ("state", "=", "posted"),
                ("time", ">=", start),
                ("time", "<=", end),
            ]
        )
        by_quantity = defaultdict(list)
        for movement in movements:
            by_quantity[movement._crypto_atomic()].append(movement)
        for line in lines.sorted(lambda line: (line.time, line.id)):
            atomic = line._crypto_atomic()
            candidates = [
                movement
                for movement in by_quantity.get(atomic, [])
                if movement.id not in taken
                and movement not in line.rejected_movement_ids
                and abs(movement.time - line.time) <= MATCH_WINDOW
            ]
            if atomic and len(candidates) == 1:
                movement = candidates[0]
                line._crypto_set(
                    movement_id=movement.id,
                    match_state="suggested",
                    match_by="amount_time",
                    candidate_movement_ids=[fields.Command.clear()],
                    note=False,
                )
                taken.add(movement.id)
            else:
                line._crypto_set(
                    movement_id=False,
                    match_state="missing_in_books",
                    match_by=False,
                    candidate_movement_ids=[fields.Command.clear()],
                    note=False,
                )

    def _crypto_refresh_gaps(self):
        """R83: movements of the place in the period that no line of the
        statement covers; notes already written are kept."""
        for statement in self:
            covered = set(statement.line_ids.movement_id.ids)
            covered.update(statement.line_ids.candidate_movement_ids.ids)
            movements = self.env["account.crypto.movement"].search(
                [
                    ("place_id", "=", statement.place_id.id),
                    ("state", "=", "posted"),
                    ("time", ">=", statement.date_from),
                    ("time", "<=", statement.date_to),
                    ("quantity_atomic", "!=", "0"),
                ]
            )
            wanted = movements.filtered(lambda m, c=covered: m.id not in c)
            gaps = statement.gap_ids
            stale = gaps.filtered(lambda gap, w=wanted: gap.movement_id not in w)
            stale.sudo().unlink()
            have = set(gaps.exists().movement_id.ids)
            self.env["account.crypto.statement.gap"].sudo().create(
                [
                    {"statement_id": statement.id, "movement_id": movement.id}
                    for movement in wanted
                    if movement.id not in have
                ]
            )

    def _crypto_money_row(self, currency):
        self.ensure_one()
        row = self.money_ids.filtered(lambda money: money.currency_id == currency)
        if row:
            return row
        journals = self.env["account.journal"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("type", "in", ("bank", "cash")),
                ("currency_id", "=", currency.id)
                if currency != self.company_id.currency_id
                else ("currency_id", "in", (False, currency.id)),
            ]
        )
        return (
            self.env["account.crypto.statement.money"]
            .sudo()
            .create(
                {
                    "statement_id": self.id,
                    "currency_id": currency.id,
                    "journal_id": journals.id if len(journals) == 1 else False,
                }
            )
        )

    def _crypto_refresh_money(self):
        """R83: money lines are not matched; they are totalled per currency
        in the tab "Dinero"."""
        for statement in self:
            for currency in statement.money_line_ids.asset_currency_id:
                statement._crypto_money_row(currency)

    # ------------------------------------------------------------------
    # closing (R86)
    def _crypto_problems(self):
        self.ensure_one()
        problems = []
        states = dict(
            self.env["account.crypto.statement.line"]
            ._fields["match_state"]
            ._description_selection(self.env)
        )
        for state in OPEN_STATES:
            count = len(
                self.coin_line_ids.filtered(lambda line, s=state: line.match_state == s)
            )
            if count:
                problems.append(
                    self.env._(
                        "%(count)s lines are «%(state)s».",
                        count=count,
                        state=states[state],
                    )
                )
        if self.gap_open_count:
            problems.append(
                self.env._(
                    "%s movements in «Missing in the source» have no note.",
                    self.gap_open_count,
                )
            )
        if self.balance_differs and not (self.balance_note or "").strip():
            problems.append(
                self.env._(
                    "The balance difference of %(coin)s (%(diff)s) is not explained.",
                    coin=self.coin_id.code,
                    diff=self.balance_difference_display,
                )
            )
        for money in self.money_ids:
            if money._crypto_differs() and not (money.note or "").strip():
                problems.append(
                    self.env._(
                        "The balance difference in %s is not explained.",
                        money.currency_id.name,
                    )
                )
        return problems

    def action_done(self):
        self._crypto_check_manager()
        self._crypto_check_draft()
        for statement in self:
            statement._crypto_match()
            problems = statement._crypto_problems()
            if problems:
                raise UserError(
                    self.env._("The statement cannot be marked as reconciled:")
                    + "\n- "
                    + "\n- ".join(problems)
                )
            statement.state = "done"
            statement._crypto_movements_matched().sudo().write(
                {"reconcile_state": "reconciled"}
            )
            self.env["account.crypto.log"]._crypto_log(
                "reconciliation",
                self.env._("Statement %s marked as reconciled.", statement.name),
                record=statement,
                company=statement.company_id,
                details={
                    "lines": len(statement.line_ids),
                    "explained": len(
                        statement.line_ids.filtered(
                            lambda line: line.match_state == "explained"
                        )
                    ),
                },
            )
        return True

    def _crypto_movements_matched(self):
        return self.line_ids.filtered(
            lambda line: line.match_state == "matched"
        ).movement_id

    def action_draft(self):
        self._crypto_check_manager()
        for statement in self.filtered(lambda s: s.state == "done"):
            statement.state = "draft"
            movements = statement._crypto_movements_matched()
            still = (
                self.env["account.crypto.statement.line"]
                .sudo()
                .search(
                    [
                        ("movement_id", "in", movements.ids),
                        ("match_state", "=", "matched"),
                        ("statement_id.state", "=", "done"),
                    ]
                )
                .movement_id
            )
            (movements - still).sudo().write({"reconcile_state": "none"})
            self.env["account.crypto.log"]._crypto_log(
                "reconciliation",
                self.env._("Statement %s set back to draft.", statement.name),
                record=statement,
                company=statement.company_id,
            )
        return True


class AccountCryptoStatementGap(models.Model):
    """A movement of the place in the period that the source does not
    report (tab "Falta en la fuente", R83, R86)."""

    _name = "account.crypto.statement.gap"
    _description = "Movement missing in the source"
    _order = "time, id"

    statement_id = fields.Many2one(
        "account.crypto.statement", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="statement_id.company_id", store=True)
    movement_id = fields.Many2one(
        "account.crypto.movement", required=True, ondelete="cascade", readonly=True
    )
    time = fields.Datetime(related="movement_id.time", store=True)
    kind = fields.Selection(related="movement_id.kind")
    quantity_display = fields.Char(related="movement_id.quantity_display")
    external_refs_text = fields.Char(related="movement_id.external_refs_text")
    note = fields.Text()

    def write(self, vals):
        if "note" in vals:
            self.env["account.crypto.statement.line"]._crypto_check_manager()
            self.statement_id._crypto_check_draft()
        return super().write(vals)


class AccountCryptoStatementMoney(models.Model):
    """Money of the source per currency (tab "Dinero", R83, R84)."""

    _name = "account.crypto.statement.money"
    _description = "Money balance of a source statement"
    _order = "currency_id"

    statement_id = fields.Many2one(
        "account.crypto.statement", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="statement_id.company_id", store=True)
    currency_id = fields.Many2one("res.currency", required=True, readonly=True)
    journal_id = fields.Many2one(
        "account.journal",
        string="Money journal",
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
    )
    lines_total = fields.Monetary(
        string="Total of the money lines", compute="_compute_amounts"
    )
    reported_text = fields.Char(
        string="Balance reported by the source",
        help="Amount in the currency, with a decimal point.",
    )
    reported_balance = fields.Monetary(
        string="Source balance", compute="_compute_amounts"
    )
    books_balance = fields.Monetary(
        string="Balance in the books at the end", compute="_compute_amounts"
    )
    difference = fields.Monetary(
        string="Difference (books − source)", compute="_compute_amounts"
    )
    note = fields.Text(string="Explanation")

    _statement_currency_unique = models.Constraint(
        "UNIQUE(statement_id, currency_id)",
        "A statement has one money row per currency.",
    )

    @api.constrains("reported_text")
    def _check_reported_text(self):
        for money in self.filtered("reported_text"):
            try:
                to_decimal(money.reported_text)
            except ValueError as error:
                raise ValidationError(
                    self.env._("%s is not an amount.", money.reported_text)
                ) from error

    @api.depends(
        "statement_id.money_line_ids.quantity_text",
        "reported_text",
        "journal_id",
        "statement_id.date_to",
    )
    def _compute_amounts(self):
        for money in self:
            total = sum(
                (
                    to_decimal(line.quantity_text)
                    for line in money.statement_id.money_line_ids
                    if line.asset_currency_id == money.currency_id
                ),
                to_decimal(0),
            )
            money.lines_total = float(total)
            books = money._crypto_books()
            money.books_balance = float(books) if books is not None else 0.0
            if money.reported_text and books is not None:
                reported = to_decimal(money.reported_text)
                money.reported_balance = float(reported)
                money.difference = money.currency_id.round(float(books - reported))
            else:
                money.reported_balance = (
                    float(to_decimal(money.reported_text))
                    if money.reported_text
                    else 0.0
                )
                money.difference = 0.0

    def _crypto_books(self):
        """Balance in the currency of the journal's default account at the
        end of the period (company time zone), or None without a journal."""
        self.ensure_one()
        statement = self.statement_id
        account = self.journal_id.default_account_id
        if not account or not statement.date_to:
            return None
        end = (
            pytz.utc.localize(statement.date_to)
            .astimezone(pytz.timezone(statement.company_id._crypto_tz()))
            .date()
        )
        domain = [
            ("account_id", "=", account.id),
            ("parent_state", "=", "posted"),
            ("date", "<=", end),
            ("company_id", "=", statement.company_id.id),
        ]
        if self.currency_id == statement.company_id.currency_id:
            field = "balance"
        else:
            field = "amount_currency"
            domain.append(("currency_id", "=", self.currency_id.id))
        groups = self.env["account.move.line"]._read_group(domain, [], [f"{field}:sum"])
        return to_decimal(groups[0][0] or 0) if groups else to_decimal(0)

    def _crypto_differs(self):
        self.ensure_one()
        if not self.reported_text:
            return False
        if not self.journal_id:
            return True
        return not self.currency_id.is_zero(self.difference)

    def write(self, vals):
        self.env["account.crypto.statement.line"]._crypto_check_manager()
        self.statement_id._crypto_check_draft()
        return super().write(vals)
