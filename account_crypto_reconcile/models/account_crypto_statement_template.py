# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Column templates to read a source's CSV file (spec R82)."""

import csv
import io
import re
from datetime import datetime

import pytz

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.base.models.res_partner import _tz_get

LINE_KINDS = [
    ("receipt", "Receipt"),
    ("deposit", "Deposit"),
    ("withdrawal", "Withdrawal"),
    ("trade", "Trade"),
    ("fee", "Fee"),
    ("transfer", "Transfer"),
    ("other", "Other"),
]
DELIMITERS = {"comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|"}
NUMBER_RE = {
    ".": re.compile(r"^[+-]?\d+(\.\d+)?$"),
    ",": re.compile(r"^[+-]?\d+(,\d+)?$"),
}
SPACES_RE = re.compile(r"[\s\u00a0\u202f]+")


class RowError(ValueError):
    """A row of a file or of a source that cannot be read; the message is
    shown to the user with the row number."""


class AccountCryptoStatementTemplate(models.Model):
    _name = "account.crypto.statement.template"
    _description = "Column template of a source file"
    _order = "name"
    _check_company_auto = True

    name = fields.Char(required=True)
    company_id = fields.Many2one(
        "res.company", help="Leave empty to share the template between companies."
    )
    active = fields.Boolean(default=True)
    delimiter = fields.Selection(
        [
            ("comma", "Comma (,)"),
            ("semicolon", "Semicolon (;)"),
            ("tab", "Tab"),
            ("pipe", "Vertical bar (|)"),
        ],
        required=True,
        default="comma",
    )
    decimal_mark = fields.Selection(
        [(".", "Point (.)"), (",", "Comma (,)")], required=True, default="."
    )
    date_format = fields.Char(
        required=True,
        default="%Y-%m-%d %H:%M:%S",
        help="Python format of the time column, for example %d/%m/%Y %H:%M. Add %z "
        "when the file gives the offset from UTC.",
    )
    tz = fields.Selection(
        _tz_get,
        string="Time zone",
        required=True,
        default="UTC",
        help="Time zone of the times in the file, unless a time carries its own "
        "offset.",
    )
    col_reference = fields.Char(string="Reference column")
    col_time = fields.Char(string="Time column", required=True, default="time")
    col_asset = fields.Char(
        string="Asset column",
        help="Empty: every row is in the place's crypto asset.",
    )
    col_amount = fields.Char(string="Amount column", required=True, default="amount")
    col_fee = fields.Char(string="Fee column")
    col_kind = fields.Char(
        string="Kind column",
        help="Empty: a positive amount is a deposit, a negative one a withdrawal.",
    )
    col_order_ref = fields.Char(string="Order reference column")
    kind_map_ids = fields.One2many(
        "account.crypto.statement.template.kind",
        "template_id",
        string="Kind values",
        copy=True,
    )

    # ------------------------------------------------------------------
    def _crypto_columns(self):
        """The columns the template names, by role."""
        self.ensure_one()
        roles = {
            "reference": self.col_reference,
            "time": self.col_time,
            "asset": self.col_asset,
            "amount": self.col_amount,
            "fee": self.col_fee,
            "kind": self.col_kind,
            "order_ref": self.col_order_ref,
        }
        return {role: (name or "").strip() for role, name in roles.items() if name}

    def _crypto_read_rows(self, content):
        """[(row number, raw dict)] from the bytes of a CSV file whose first
        row names the columns. A file without a column the template names is
        refused as a whole."""
        self.ensure_one()
        text = self._crypto_decode(content)
        reader = csv.reader(io.StringIO(text), delimiter=DELIMITERS[self.delimiter])
        try:
            header = [name.strip() for name in next(reader)]
        except StopIteration as error:
            raise UserError(self.env._("The file is empty.")) from error
        except csv.Error as error:
            raise UserError(
                self.env._("The file cannot be read as CSV: %s", error)
            ) from error
        missing = [
            name for name in self._crypto_columns().values() if name not in header
        ]
        if missing:
            raise UserError(
                self.env._(
                    "The file has no column %(columns)s, which the template "
                    "%(template)s names. Columns in the file: %(found)s.",
                    columns=", ".join(f"«{name}»" for name in missing),
                    template=self.name,
                    found=", ".join(header),
                )
            )
        rows = []
        try:
            for values in reader:
                number = reader.line_num
                if not any(value.strip() for value in values):
                    continue
                rows.append((number, header, values))
        except csv.Error as error:
            raise UserError(
                self.env._(
                    "The file cannot be read as CSV after row %(row)s: %(error)s",
                    row=reader.line_num,
                    error=error,
                )
            ) from error
        return rows

    @staticmethod
    def _crypto_decode(content):
        if isinstance(content, str):
            return content
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError:
            return content.decode("cp1252", errors="replace")

    def _crypto_parse_row(self, header, values):
        """A row of the file as the dict that statements take (see
        ``account.crypto.statement._crypto_add_rows``). Raises RowError."""
        self.ensure_one()
        _ = self.env._
        if len(values) < len(header):
            raise RowError(
                _(
                    "the row has %(found)s columns and the header %(expected)s.",
                    found=len(values),
                    expected=len(header),
                )
            )
        raw = dict(zip(header, values, strict=False))
        columns = self._crypto_columns()

        def cell(role):
            name = columns.get(role)
            return (raw.get(name) or "").strip() if name else ""

        amount_text = cell("amount")
        if not amount_text:
            raise RowError(_("the column «%s» is empty.", columns["amount"]))
        quantity = self._crypto_number(amount_text)
        fee_text = cell("fee")
        fee = self._crypto_number(fee_text) if fee_text else "0"
        return {
            "reference": cell("reference"),
            "time": self._crypto_time(cell("time"), columns["time"]),
            "kind": self._crypto_kind(cell("kind"), quantity),
            "asset": cell("asset"),
            "quantity": quantity,
            "fee": fee,
            "order_ref": cell("order_ref"),
            "raw": raw,
            "amount_shown": amount_text,
            "fee_shown": fee_text or "0",
        }

    def _crypto_number(self, text):
        """A number written with the template's decimal mark, as a plain
        decimal text with a point. Nothing else is accepted: no thousands
        separator, no exponent, and no other decimal mark, so that a file
        read with the wrong template is refused instead of misread."""
        compact = SPACES_RE.sub("", text)
        if not NUMBER_RE[self.decimal_mark].match(compact):
            raise RowError(
                self.env._(
                    "«%(value)s» is not a number written with the decimal mark "
                    "«%(mark)s».",
                    value=text,
                    mark=self.decimal_mark,
                )
            )
        return compact.replace(",", ".").lstrip("+")

    def _crypto_time(self, text, column):
        """A naive UTC datetime from the time column."""
        _ = self.env._
        if not text:
            raise RowError(_("the column «%s» is empty.", column))
        try:
            value = datetime.strptime(text, self.date_format)
        except ValueError as error:
            raise RowError(
                _(
                    "the time «%(value)s» does not follow the format %(format)s.",
                    value=text,
                    format=self.date_format,
                )
            ) from error
        if value.tzinfo is not None:
            return value.astimezone(pytz.utc).replace(tzinfo=None)
        try:
            local = pytz.timezone(self.tz).localize(value, is_dst=None)
        except (pytz.AmbiguousTimeError, pytz.NonExistentTimeError) as error:
            raise RowError(
                _(
                    "the time «%(value)s» does not exist or happens twice in the "
                    "time zone %(tz)s (change of daylight-saving time).",
                    value=text,
                    tz=self.tz,
                )
            ) from error
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    def _crypto_kind(self, text, quantity):
        if not self.col_kind:
            return "withdrawal" if quantity.startswith("-") else "deposit"
        wanted = text.strip().casefold()
        for item in self.kind_map_ids:
            if item.value.strip().casefold() == wanted:
                return item.kind
        if wanted in dict(LINE_KINDS):
            return wanted
        raise RowError(
            self.env._(
                "the kind «%(value)s» is not in the template's list of kinds "
                "(%(known)s).",
                value=text,
                known=", ".join(self.kind_map_ids.mapped("value")) or "-",
            )
        )


class AccountCryptoStatementTemplateKind(models.Model):
    _name = "account.crypto.statement.template.kind"
    _description = "Kind value of a column template"

    template_id = fields.Many2one(
        "account.crypto.statement.template", required=True, ondelete="cascade"
    )
    value = fields.Char(string="Value in the file", required=True)
    kind = fields.Selection(LINE_KINDS, required=True)

    _template_value_unique = models.Constraint(
        "UNIQUE(template_id, value)", "Each value appears once in a template."
    )

    @api.depends("value", "kind")
    def _compute_display_name(self):
        kinds = dict(self._fields["kind"]._description_selection(self.env))
        for item in self:
            item.display_name = f"{item.value} → {kinds.get(item.kind, '')}"
