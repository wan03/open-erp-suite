# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Spanish for every user-visible string (issue #228, spec "User-visible
texts")."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import ChargeCommon


@tagged("post_install", "-at_install")
class TestTranslations(ChargeCommon):
    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation, none
        fuzzy, and the POT is up to date with the code."""
        po = PoFileReader(file_path("payment_charge_request/i18n/es.po")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        pot = PoFileReader(
            file_path("payment_charge_request/i18n/payment_charge_request.pot")
        ).pofile
        missing = {entry.msgid for entry in pot} - {entry.msgid for entry in po}
        self.assertFalse(missing)

    def test_labels_in_spanish(self):
        """R2, R50, R55, R100: labels as the spec gives them."""
        env = self.env(context=dict(self.env.context, lang="es_DO"))
        wizard_fields = env["payment.charge.request.wizard"].fields_get(
            [
                "partner_id",
                "amount",
                "currency_id",
                "description",
                "expiry_date",
                "allow_partial",
                "min_partial_amount",
                "provider_ids",
                "no_reminders",
            ],
            ["string"],
        )
        self.assertEqual(
            {name: values["string"] for name, values in wizard_fields.items()},
            {
                "partner_id": "Cliente",
                "amount": "Monto",
                "currency_id": "Moneda",
                "description": "Concepto",
                "expiry_date": "Vence",
                "allow_partial": "Permitir pagos parciales",
                "min_partial_amount": "Pago mínimo",
                "provider_ids": "Métodos de pago",
                "no_reminders": "Sin recordatorios",
            },
        )
        states = dict(
            env["payment.charge.request"].fields_get(["state"], ["selection"])["state"][
                "selection"
            ]
        )
        self.assertEqual(
            states,
            {
                "issued": "Creado",
                "sent": "Enviado",
                "opened": "Abierto",
                "partial": "Pagado en parte",
                "paid": "Pagado",
                "partly_refunded": "Reembolsado en parte",
                "refunded": "Reembolsado",
                "expired": "Vencido",
                "cancelled": "Anulado",
            },
        )
        policy = env["res.company"].fields_get(
            ["charge_invoice_policy"], ["string", "selection"]
        )["charge_invoice_policy"]
        self.assertEqual(policy["string"], "Factura de los cobros")
        self.assertEqual(
            dict(policy["selection"]),
            {
                "auto_post": "Facturar y validar al recibir el pago",
                "auto_draft": "Crear la factura en borrador al recibir el pago",
                "manual": "Facturar más tarde (pago a cuenta)",
            },
        )
        company_fields = env["res.company"].fields_get(
            [
                "charge_product_id",
                "charge_default_validity_days",
                "charge_reminder_auto",
                "charge_reminder_days",
                "charge_reminder_before_expiry_days",
                "charge_customer_receipt",
                "charge_paid_activity",
                "charge_expired_activity",
                "charge_accounting_user_id",
            ],
            ["string"],
        )
        self.assertEqual(
            {name: values["string"] for name, values in company_fields.items()},
            {
                "charge_product_id": "Producto de los cobros sin pedido",
                "charge_default_validity_days": "Vigencia por defecto (días)",
                "charge_reminder_auto": "Recordatorios automáticos",
                "charge_reminder_days": "Días después del envío",
                "charge_reminder_before_expiry_days": "Días antes del vencimiento",
                "charge_customer_receipt": "Enviar recibo al cliente",
                "charge_paid_activity": "Actividad al cobrar",
                "charge_expired_activity": "Actividad al vencer",
                "charge_accounting_user_id": "Responsable contable de los cobros",
            },
        )
        self.assertEqual(env["ir.model"]._get("payment.charge.request").name, "Cobro")
        subtypes = {
            "mt_charge_opened": "Cobro abierto",
            "mt_charge_in_progress": "Pago en proceso",
            "mt_charge_received": "Pago recibido",
            "mt_charge_paid": "Cobro pagado",
            "mt_charge_failed": "Pago no completado",
            "mt_charge_expired": "Cobro vencido",
            "mt_charge_refund": "Reembolso",
        }
        for xmlid, name in subtypes.items():
            self.assertEqual(
                env.ref(f"payment_charge_request.{xmlid}").name, name, xmlid
            )
        self.assertEqual(
            env.ref("payment_charge_request.mail_template_charge_receipt").name,
            "Cobro: recibo de pago",
        )
        self.assertEqual(
            env.ref("payment_charge_request.ir_cron_charge_expire_remind").name,
            "Cobros: vencimientos y recordatorios",
        )

    def test_views_in_spanish(self):
        """Screens: buttons and the settings group in Spanish."""
        env = self.env(context=dict(self.env.context, lang="es_DO"))
        arch = env["payment.charge.request.wizard"].get_views([(False, "form")])[
            "views"
        ]["form"]["arch"]
        for label in (
            "Vista previa",
            "Atrás",
            "Crear enlace",
            "Listo",
            "Ver en grande",
            "Enviar por correo",
            "El cliente no tiene correo electrónico.",
        ):
            self.assertIn(label, arch)
        arch = env["res.partner"].get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn('string="Cobrar"', arch)
        arch = env["payment.charge.request"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        for label in (
            "Compartir",
            "Enviar recordatorio",
            "Generar nuevo enlace",
            "Anular",
            "Crear factura",
            "Reembolsar",
            "Registrar reembolso externo",
            "Pagos",
            "Facturas",
            "Reembolsos",
            "Seguimiento",
            "Pago en proceso",
            "Pagado de más",
            "Pagado tras anular",
        ):
            self.assertIn(label, arch)
        arch = env["res.config.settings"].get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        for label in (
            "Cobros",
            "Consulte a su contador. Solo una consulta formal a la DGII da una "
            "respuesta vinculante.",
            "DGII, respuesta oficial a una consulta de mayo de 2026 (Reglamento "
            "293-11, art. 7): el cobro parcial o total genera el ITBIS.",
            "Diseño propio: igual que la anterior, con revisión antes de emitir.",
            "DGII, respuesta a una consulta de febrero de 2025: el anticipo se "
            "factura al prestar el servicio. Comportamiento estándar de Community.",
        ):
            self.assertIn(label, arch)
