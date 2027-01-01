# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data for the reconciliation tests (spec section J): M1's
fictional company of D.4 and R91, a confirmed policy, a column template and
helpers to post movements with external references. All names, amounts and
references are made up."""

from odoo import Command

from odoo.addons.account_crypto_ledger.tests.common import CryptoLedgerCommon

# Test 38's file: delimiter ";", decimal ",", date "%d/%m/%Y %H:%M", local time
# of America/Santo_Domingo (UTC-4). Row 1 has the reference of movement A and
# its quantity; row 2 has no reference and the quantity of movement B, which is
# 30 hours later; row 3 has the reference of movement C and one satoshi more.
CSV_TEST_38 = (
    "Referencia;Fecha;Moneda;Cantidad;Comision;Tipo;Orden\n"
    "PAGO-0001;15/01/2027 10:00;BTC;0,00200000;0;Cobro;\n"
    ";16/01/2027 10:00;BTC;0,00100000;0;Cobro;\n"
    "PAGO-0003;20/01/2027 08:00;BTC;0,00050001;0;Cobro;\n"
)
CSV_HEADER = "Referencia;Fecha;Moneda;Cantidad;Comision;Tipo;Orden\n"


class CryptoReconcileCommon(CryptoLedgerCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["account_crypto_reconcile"], ["es_DO"], overwrite=True
        )
        cls.policy = cls.make_policy()
        cls.Statement = cls.env["account.crypto.statement"]
        cls.Line = cls.env["account.crypto.statement.line"]
        cls.Template = cls.env["account.crypto.statement.template"]
        cls.template = cls.Template.create(
            {
                "name": "Exportación de ejemplo",
                "delimiter": "semicolon",
                "decimal_mark": ",",
                "date_format": "%d/%m/%Y %H:%M",
                "tz": "America/Santo_Domingo",
                "col_reference": "Referencia",
                "col_time": "Fecha",
                "col_asset": "Moneda",
                "col_amount": "Cantidad",
                "col_fee": "Comision",
                "col_kind": "Tipo",
                "col_order_ref": "Orden",
                "kind_map_ids": [
                    Command.create({"value": "Cobro", "kind": "receipt"}),
                    Command.create({"value": "Deposito", "kind": "deposit"}),
                    Command.create({"value": "Retiro", "kind": "withdrawal"}),
                    Command.create({"value": "Operacion", "kind": "trade"}),
                    Command.create({"value": "Comision", "kind": "fee"}),
                    Command.create({"value": "Traslado", "kind": "transfer"}),
                ],
            }
        )

    @classmethod
    def movement(cls, place, quantity, when, refs=None, cost=100.0):
        """A posted receipt with external references, as a provider module
        posts it (counterpart: the outstanding receipts account)."""
        movement = cls.Movement.create(
            {
                "kind": "receipt",
                "place_id": place.id,
                "time": cls.utc(when),
                "quantity_atomic": str(place.coin_id._crypto_parse(quantity)),
                "cost": cost,
                "external_refs": refs or False,
            }
        )
        movement._crypto_post([{"account": cls.acc_out_receipts, "balance": -cost}])
        return movement

    @classmethod
    def disposal(cls, place, quantity, when, refs=None, proceeds=50.0):
        """A posted conversion out for USD credited to "Kraken – USD", with
        external references (the order id), as a connector posts it."""
        movement = cls.Movement.create(
            {
                "kind": "conversion_out",
                "place_id": place.id,
                "time": cls.utc(when),
                "quantity_atomic": str(-place.coin_id._crypto_parse(quantity)),
                "fair_value": proceeds,
                "proceeds": proceeds,
                "target_currency_id": cls.usd.id,
                "external_refs": refs or False,
            }
        )
        movement._crypto_post(
            [
                {
                    "account": cls.acc_exchange_usd,
                    "balance": proceeds,
                    "currency": cls.usd,
                    "amount_currency": round(proceeds / 61.0, 2),
                }
            ]
        )
        return movement

    @classmethod
    def statement(
        cls,
        place=None,
        date_from="2027-01-01 00:00:00",
        date_to="2027-01-31 23:59:59",
        source="file",
    ):
        return cls.Statement.create(
            {
                "place_id": (place or cls.p_btc_w).id,
                "source": source,
                "date_from": cls.utc(date_from),
                "date_to": cls.utc(date_to),
            }
        )

    def import_csv(self, statement, text, template=None):
        return statement._crypto_import_file(
            text.encode("utf-8"), template or self.template
        )

    @staticmethod
    def line(statement, reference=None, quantity_atomic=None):
        lines = statement.line_ids
        if reference is not None:
            lines = lines.filtered(lambda line: (line.reference or "") == reference)
        if quantity_atomic is not None:
            lines = lines.filtered(
                lambda line: line.quantity_atomic == str(quantity_atomic)
            )
        return lines

    def snapshot(self, movements):
        """Everything of the movements and their entries that reconciling
        must leave alone (the issue: reconciling never changes a posted
        movement or entry by itself)."""
        fields = [
            name
            for name, field in self.Movement._fields.items()
            if field.store
            and name
            not in (
                "reconcile_state",
                "write_date",
                "write_uid",
                "__last_update",
            )
            and field.type not in ("one2many", "many2many")
        ]
        movements.invalidate_recordset()
        moves = movements.move_id
        return (
            movements.read(fields),
            moves.read(["state", "date", "name", "write_date"]),
            moves.line_ids.read(
                ["account_id", "debit", "credit", "amount_currency", "reconciled"]
            ),
        )
