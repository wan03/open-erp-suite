# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data of spec R91 and section D.4: a fictional company, its
accounts, places and users. Other crypto modules reuse it."""

from datetime import datetime

from odoo import Command, fields
from odoo.tests import Form, new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

POLICY_D4 = {
    "cost_method": "fifo",
    "lot_pooling": "place",
    "measurement": "cost",
    "tax_gain_timing": "each_disposal",
    "tax_gain_class": "undecided",
    "long_term_days": "365",
    "closing_price_source": "manual",
    "cutoff_time": "23:59:59",
}


class CryptoLedgerCommon(AccountTestInvoicingCommon):
    """Tienda Ejemplo SRL, DOP, America/Santo_Domingo (spec D.4)."""

    @classmethod
    def setup_independent_company(cls, **kwargs):
        if cls.env.registry.loaded:
            dop = cls._enable_currency("DOP")
            return cls._create_company(name="Tienda Ejemplo SRL", currency_id=dop.id)
        return super().setup_independent_company(**kwargs)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["account_crypto_ledger"], ["es_DO"], overwrite=True
        )
        cls.company = cls.env.company
        cls.env.user.group_ids += cls.env.ref(
            "account_crypto_ledger.group_crypto_manager"
        ) + cls.env.ref("account_crypto_ledger.group_crypto_accountant")
        cls.dop = cls.company.currency_id
        cls.company.partner_id.tz = "America/Santo_Domingo"
        cls.usd = cls.setup_other_currency(
            "USD",
            rates=[
                ("2027-01-10", 1 / 60.0),
                ("2027-01-15", 1 / 61.0),
                ("2027-01-31", 1 / 62.0),
            ],
        )
        Account = cls.env["account.account"]

        def account(code, name, account_type, **extra):
            return Account.create(
                {
                    "code": code,
                    "name": name,
                    "account_type": account_type,
                    "company_ids": [Command.set(cls.company.ids)],
                    **extra,
                }
            )

        cls.acc_receivable = account(
            "1102.01", "Cuentas por cobrar clientes", "asset_receivable", reconcile=True
        )
        cls.acc_exchange_usd = account(
            "1106.01",
            "Fondos en exchange - USD",
            "asset_current",
            currency_id=cls.usd.id,
        )
        # Community's default outstanding accounts of the company (R38)
        receipts, payments = cls.company._crypto_outstanding_accounts()
        receipts.write({"code": "1109.01", "name": "Cobros pendientes de conciliar"})
        payments.write({"code": "2109.01", "name": "Pagos pendientes de conciliar"})
        cls.acc_out_receipts = receipts
        cls.acc_btc_wallet = account(
            "1105.01", "Criptoactivos BTC - billetera propia", "asset_current"
        )
        cls.acc_btc_exchange = account(
            "1105.02", "Criptoactivos BTC - en exchange", "asset_current"
        )
        cls.acc_usdt = account(
            "1105.03", "Criptoactivos USDT - Binance Pay", "asset_current"
        )
        cls.acc_xmr = account(
            "1105.04", "Criptoactivos XMR - billetera propia", "asset_current"
        )
        cls.acc_adjust = account(
            "1105.90", "Ajuste de medicion de criptoactivos", "asset_current"
        )
        cls.acc_payable = account(
            "2101.01",
            "Cuentas por pagar proveedores",
            "liability_payable",
            reconcile=True,
        )
        cls.acc_out_payments = payments
        cls.acc_surplus = account("3501.01", "Superavit por revaluacion", "equity")
        cls.acc_retained = account("3502.01", "Resultados acumulados", "equity")
        cls.acc_gain = account("4201.01", "Ganancia realizada", "income_other")
        cls.acc_remeasure_gain = account(
            "4201.02", "Ganancia por medicion", "income_other"
        )
        cls.acc_surcharge = account(
            "4201.03", "Recargo por comision de red", "income_other"
        )
        cls.acc_refund_diff = account(
            "4201.04", "Diferencia en devoluciones", "income_other"
        )
        cls.acc_loss = account("6201.01", "Perdida realizada", "expense_other")
        cls.acc_fees = account("6201.02", "Comisiones de red", "expense")
        cls.acc_remeasure_loss = account(
            "6201.03", "Perdida por medicion", "expense_other"
        )
        cls.kraken_usd = cls.env["account.journal"].create(
            {
                "name": "Kraken – USD",
                "code": "KUSD",
                "type": "bank",
                "currency_id": cls.usd.id,
                "default_account_id": cls.acc_exchange_usd.id,
                "company_id": cls.company.id,
            }
        )
        cls.bank_dop = cls.company_data["default_journal_bank"]
        Coin = cls.env["account.crypto.coin"]
        cls.btc = cls.env.ref("account_crypto_ledger.coin_btc")
        cls.usdt = cls.env.ref("account_crypto_ledger.coin_usdt")
        cls.xmr = cls.env.ref("account_crypto_ledger.coin_xmr")
        assert Coin.search_count([("code", "in", ("BTC", "USDT", "XMR"))]) == 3
        Place = cls.env["account.crypto.place"]
        cls.p_btc_w = Place.create(
            {
                "name": "Billetera BTCPay – BTC",
                "coin_id": cls.btc.id,
                "kind": "own_wallet",
                "network": "bitcoin",
                "account_id": cls.acc_btc_wallet.id,
            }
        )
        cls.p_btc_x = Place.create(
            {
                "name": "Kraken – BTC",
                "coin_id": cls.btc.id,
                "kind": "exchange",
                "network": "bitcoin",
                "account_id": cls.acc_btc_exchange.id,
            }
        )
        cls.p_usdt_b = Place.create(
            {
                "name": "Binance Pay – USDT",
                "coin_id": cls.usdt.id,
                "kind": "processor",
                "network": "internal",
                "account_id": cls.acc_usdt.id,
            }
        )
        cls.p_xmr_w = Place.create(
            {
                "name": "Billetera BTCPay – XMR",
                "coin_id": cls.xmr.id,
                "kind": "own_wallet",
                "network": "monero",
                "account_id": cls.acc_xmr.id,
            }
        )
        cls.customer = cls.env["res.partner"].create({"name": "Cliente Ejemplo A"})
        cls.supplier = cls.env["res.partner"].create({"name": "Proveedor Ejemplo B"})
        for partner in cls.customer | cls.supplier:
            partner.with_company(cls.company).write(
                {
                    "property_account_receivable_id": cls.acc_receivable.id,
                    "property_account_payable_id": cls.acc_payable.id,
                }
            )
        cls.carla = new_test_user(
            cls.env,
            login="carla_gestora",
            name="Carla Gestora",
            groups="base.group_user,account_crypto_ledger.group_crypto_manager",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
            tz="America/Santo_Domingo",
        )
        cls.dario = new_test_user(
            cls.env,
            login="dario_contador",
            name="Dario Contador",
            groups="base.group_user,account_crypto_ledger.group_crypto_accountant",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
            tz="America/Santo_Domingo",
        )
        cls.env = cls.env(context=dict(cls.env.context, lang="es_DO"))
        cls.Movement = cls.env["account.crypto.movement"]

    # ------------------------------------------------------------------
    @classmethod
    def make_policy(cls, effective="2027-01-01", confirm=True, **choices):
        values = dict(POLICY_D4, **choices)
        policy = cls.env["account.crypto.policy"].create(
            {
                "company_id": cls.company.id,
                "effective_date": effective,
                "gain_account_id": cls.acc_gain.id,
                "loss_account_id": cls.acc_loss.id,
                "fee_account_id": cls.acc_fees.id,
                "adjustment_account_id": cls.acc_adjust.id,
                "remeasure_loss_account_id": cls.acc_remeasure_loss.id,
                "remeasure_gain_account_id": cls.acc_remeasure_gain.id,
                "surplus_account_id": cls.acc_surplus.id,
                "retained_account_id": cls.acc_retained.id,
                "refund_difference_account_id": cls.acc_refund_diff.id,
                "surcharge_account_id": cls.acc_surcharge.id,
                **values,
            }
        )
        if confirm:
            policy.action_confirm()
        return policy

    @staticmethod
    def utc(text):
        return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")

    @classmethod
    def price(cls, coin, price, when, currency=None, source="manual"):
        return cls.env["account.crypto.price"].create(
            {
                "coin_id": coin.id,
                "quote_currency_id": (currency or cls.usd).id,
                "price_text": price,
                "time": cls.utc(when) if isinstance(when, str) else when,
                "source": source,
            }
        )

    @classmethod
    def opening(cls, place, quantity, cost, when, basis=None, acquired=None):
        """An opening lot through the "Saldo inicial" wizard (R34)."""
        wizard = (
            cls.env["account.crypto.opening.wizard"]
            .with_context(default_place_id=place.id)
            .create(
                {
                    "time": cls.utc(when),
                    "account_id": cls.acc_retained.id,
                    "line_ids": [
                        Command.create(
                            {
                                "acquired_at": cls.utc(acquired or when),
                                "quantity_text": quantity,
                                "cost": cost,
                                "tax_basis": cost if basis is None else basis,
                            }
                        )
                    ],
                }
            )
        )
        wizard.action_post()
        return cls.Movement.search(
            [("place_id", "=", place.id)], order="id desc", limit=1
        )

    @classmethod
    def receipt(cls, place, quantity, cost, when, partner=None):
        """A receipt through M1's API, as a provider module posts it
        (counterpart: the outstanding receipts account)."""
        movement = cls.Movement.create(
            {
                "kind": "receipt",
                "place_id": place.id,
                "time": cls.utc(when),
                "quantity_atomic": str(place.coin_id._crypto_parse(quantity)),
                "cost": cost,
                "partner_id": partner.id if partner else False,
            }
        )
        movement._crypto_post(
            [{"account": cls.acc_out_receipts, "balance": -cost, "partner": partner}]
        )
        return movement

    def sale(self, place, quantity, when, journal=None, net=0.0, fee=0.0, **extra):
        """ "Registrar venta manual" for money (R34)."""
        wizard = (
            self.env["account.crypto.sale.wizard"]
            .with_context(default_place_id=place.id)
            .create(
                {
                    "time": self.utc(when),
                    "quantity_text": quantity,
                    "target": "money",
                    "journal_id": (journal or self.kraken_usd).id,
                    "net_amount": net,
                    "fee_amount": fee,
                    **extra,
                }
            )
        )
        action = wizard.action_post()
        return self.Movement.browse(action.get("res_id")) or self.Movement.search(
            action["domain"]
        )

    def transfer(self, source, destination, quantity, when, fee=None, price=None):
        wizard = (
            self.env["account.crypto.transfer.wizard"]
            .with_context(default_place_id=source.id)
            .create(
                {
                    "destination_id": destination.id,
                    "time": self.utc(when),
                    "quantity_text": quantity,
                    "fee_text": fee,
                    "price_id": price.id if price else False,
                }
            )
        )
        action = wizard.action_post()
        return self.Movement.search(action["domain"], order="id")

    def entry_lines(self, move):
        """(account code, debit, credit, amount in foreign currency or None),
        sorted, to compare with the spec's tables."""
        result = []
        for line in move.line_ids:
            foreign = (
                line.amount_currency
                if line.currency_id != self.company.currency_id
                else None
            )
            result.append(
                (
                    line.account_id.code,
                    round(line.debit, 2),
                    round(line.credit, 2),
                    foreign,
                )
            )
        return sorted(result)

    def assertEntry(self, move, expected):
        self.assertEqual(
            self.entry_lines(move),
            sorted((code, debit, credit, cur) for code, debit, credit, cur in expected),
        )

    def assertLedgerAgrees(self):
        """R22: "Verificar submayor" reports no difference."""
        check = self.env["account.crypto.check"].create({"company_id": self.company.id})
        self.assertEqual(
            self.Movement._crypto_check_subledger(self.company), []
        )
        self.assertEqual(check.difference_count, 0)

    def invoice(self, move_type, partner, amount, date, currency=None):
        move = self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": partner.id,
                "invoice_date": date,
                "date": date,
                "currency_id": (currency or self.usd).id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Servicio de ejemplo",
                            "quantity": 1,
                            "price_unit": amount,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
            }
        )
        move.action_post()
        return move

    @staticmethod
    def form(record_or_model, view=None):
        return Form(record_or_model, view=view)

    @staticmethod
    def date(text):
        return fields.Date.to_date(text)
