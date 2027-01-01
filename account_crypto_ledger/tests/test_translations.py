# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R4: every user-visible string has a Spanish translation, with the
wording the spec gives."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import CryptoLedgerCommon


@tagged("post_install", "-at_install")
class TestTranslations(CryptoLedgerCommon):
    def test_es_po_complete(self):
        """R4: every term of the POT is translated in es.po, none fuzzy, and
        both files have the same terms."""
        po = PoFileReader(file_path("account_crypto_ledger/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("account_crypto_ledger/i18n/account_crypto_ledger.pot")
        ).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def selection(self, model, field):
        return dict(self.env[model]._fields[field]._description_selection(self.env))

    def test_r4_spec_wording(self):
        """R4: the Spanish labels the spec gives (terms table, R16, R20, C.2,
        R14)."""
        kinds = self.selection("account.crypto.movement", "kind")
        self.assertEqual(
            kinds,
            {
                "receipt": "Cobro recibido",
                "purchase": "Compra",
                "conversion_in": "Entrada por conversión",
                "transfer_in": "Entrada por traslado",
                "transfer_out": "Salida por traslado",
                "conversion_out": "Salida por conversión",
                "network_fee": "Comisión de red",
                "processor_fee": "Comisión del procesador",
                "exchange_fee": "Comisión del exchange",
                "refund": "Devolución a cliente",
                "supplier_payment": "Pago a proveedor",
                "other_out": "Otra salida",
                "remeasurement": "Revaluación de cierre",
                "opening": "Saldo inicial",
            },
        )
        self.assertEqual(
            self.selection("account.crypto.movement", "state"),
            {"draft": "Borrador", "posted": "Registrado", "cancelled": "Anulado"},
        )
        self.assertEqual(
            self.selection("account.crypto.place", "kind"),
            {
                "own_wallet": "Billetera propia",
                "processor": "Saldo en procesador de pagos",
                "exchange": "Cuenta en exchange",
                "swap": "Servicio de intercambio",
            },
        )
        self.assertEqual(
            self.selection("account.crypto.policy", "cost_method"),
            {
                "fifo": "Primero en entrar, primero en salir",
                "average": "Costo promedio ponderado",
                "specific": "Identificación específica",
            },
        )
        self.assertEqual(
            self.selection("account.crypto.policy", "specific_order"),
            {
                "fifo": "Más antiguo primero",
                "lifo": "Más reciente primero",
                "hifo": "Costo más alto primero",
                "lofo": "Costo más bajo primero",
            },
        )
        self.assertEqual(
            self.selection("account.crypto.policy", "measurement"),
            {
                "cost": "Costo, sin ajustes de cierre",
                "cost_impairment": "Costo menos deterioro",
                "revaluation": "Revaluación con superávit en patrimonio",
                "fair_value_pl": "Valor razonable con cambios en resultados",
                "inventory_nrv": "Inventario al menor entre costo y valor neto "
                "realizable",
                "broker_fv_less_costs": "Inventario de intermediario a valor razonable "
                "menos costos de venta",
            },
        )
        self.assertEqual(
            self.selection("account.crypto.policy", "tax_gain_timing"),
            {
                "each_disposal": "En cada disposición (venta, permuta, pago o "
                "comisión)",
                "on_money": "Solo al convertir en dinero",
            },
        )
        self.assertEqual(
            self.selection("account.crypto.policy", "tax_gain_class"),
            {
                "capital": "Ganancia de capital",
                "ordinary": "Renta ordinaria",
                "undecided": "Sin definir (consultar)",
            },
        )
        self.assertEqual(
            self.selection("account.crypto.policy", "lot_pooling"),
            {
                "place": "Por ubicación (billetera o cuenta)",
                "company": "Por empresa (todas las ubicaciones juntas)",
            },
        )
        self.assertEqual(
            self.selection("account.crypto.policy", "closing_price_source"),
            {
                "connector_ticker": "Precio del exchange a la hora de corte",
                "manual": "Precio ingresado por el usuario",
            },
        )
        # other modules add choices here (account_crypto_conversion adds
        # "convert"): check this module's choice, whatever else is installed
        self.assertEqual(
            self.selection("account.crypto.coin.setting", "on_receipt")["hold"],
            "Mantener",
        )
        self.assertEqual(
            self.selection("account.crypto.pay.wizard", "refund_mode"),
            {
                "document_amount": "Importe del documento al precio actual",
                "same_quantity": "Misma cantidad de criptoactivo",
            },
        )
        Policy = self.env["account.crypto.policy"]
        labels = {
            name: Policy._fields[name].get_description(self.env)["string"]
            for name in (
                "cost_method",
                "specific_order",
                "lot_pooling",
                "measurement",
                "impairment_reversal",
                "selling_costs_pct",
                "surplus_transfer",
                "tax_gain_timing",
                "tax_gain_class",
                "long_term_days",
                "closing_price_source",
                "cutoff_time",
            )
        }
        self.assertEqual(
            labels,
            {
                "cost_method": "Método de costo",
                "specific_order": "Orden permanente para identificación específica",
                "lot_pooling": "Agrupación de lotes",
                "measurement": "Medición posterior",
                "impairment_reversal": "Revertir deterioros hasta el costo",
                "selling_costs_pct": "Costos de venta estimados, %",
                "surplus_transfer": "Al vender bajo revaluación, trasladar el "
                "superávit "
                "a resultados acumulados",
                "tax_gain_timing": "Momento de la ganancia fiscal",
                "tax_gain_class": "Clasificación de la ganancia fiscal",
                "long_term_days": "Días para largo plazo",
                "closing_price_source": "Precio de cierre",
                "cutoff_time": "Hora de corte",
            },
        )
        menus = self.env.ref(
            "account_crypto_ledger.menu_crypto_remeasure"
        ).with_context(lang="es_DO")
        self.assertEqual(menus.name, "Revaluación de cierre")
        self.assertEqual(
            self.env.ref("account_crypto_ledger.menu_crypto_policy")
            .with_context(lang="es_DO")
            .name,
            "Política",
        )
        self.assertEqual(
            self.env.ref("account_crypto_ledger.menu_crypto_root")
            .with_context(lang="es_DO")
            .name,
            "Criptoactivos",
        )
