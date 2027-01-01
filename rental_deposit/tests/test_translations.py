# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged
from odoo.tools.misc import file_path, formatLang
from odoo.tools.translate import PoFileReader

from odoo.addons.rental_return.tests.common import local

from .common import RentalDepositCommon


@tagged("post_install", "-at_install")
class TestTranslations(RentalDepositCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_419")
        cls.env["ir.module.module"]._load_module_terms(
            ["rental_deposit"], ["es_419"], overwrite=True
        )

    def test_t27_es_po_complete(self):
        """T27 (R6): every term of the module's POT has a Spanish translation
        in es.po, none fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path("rental_deposit/i18n/es.po")).pofile
        pot = PoFileReader(file_path("rental_deposit/i18n/rental_deposit.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_t27_block_message_in_spanish(self):
        """T27 (R88, section G): the block message in Spanish."""
        order = self._quotation(rental_deposit_due="before_confirmation")
        es = order.with_context(lang="es_419")
        with freeze_time(local("2027-02-25 10:00")):
            with self.assertRaises(UserError) as error:
                es.action_confirm()
        amount = formatLang(es.env, 10000.0, currency_obj=order.currency_id)
        self.assertEqual(
            str(error.exception),
            f"El depósito de garantía del pedido {order.name} no se ha cobrado "
            f"por completo (pendiente: {amount}). Regístrelo o pida a un gestor "
            "que autorice la entrega sin depósito.",
        )

    def test_t27_spanish_terms(self):
        """T27 (section G): states, modes, menu, actions and the receipt's
        note in Spanish."""
        Deposit = self.env["rental.deposit"].with_context(lang="es_419")
        states = dict(Deposit.fields_get(["state"])["state"]["selection"])
        self.assertEqual(
            states,
            {
                "draft": "Borrador",
                "requested": "Solicitado",
                "partial": "Cobrado en parte",
                "paid": "Cobrado",
                "settled": "Liquidado",
                "cancel": "Cancelado",
            },
        )
        Order = self.env["sale.order"].with_context(lang="es_419")
        modes = dict(
            Order.fields_get(["rental_deposit_mode"])["rental_deposit_mode"][
                "selection"
            ]
        )
        self.assertEqual(modes["none"], "Sin depósito")
        self.assertEqual(modes["products"], "Según los productos")
        self.assertEqual(
            Order.fields_get(["rental_deposit_required"])["rental_deposit_required"][
                "string"
            ],
            "Depósito de garantía",
        )
        self.assertEqual(
            self.env.ref("rental_deposit.menu_rental_deposits")
            .with_context(lang="es_419")
            .name,
            "Depósitos",
        )
        order = self._so_a()
        deposit = order.rental_deposit_id.with_context(lang="es_419")
        self.assertEqual(deposit.action_register()["name"], "Registrar depósito")
        self.assertEqual(
            self.env["ir.model"]
            .with_context(lang="es_419")
            ._get("rental.deposit")
            .name,
            "Depósito de garantía",
        )
        # The receipt, in the customer's language, says it is not a fiscal
        # document.
        self.customer.lang = "es_419"
        payment = self._register(order.rental_deposit_id)
        html = (
            self.env["ir.actions.report"]
            .with_context(lang="es_419")
            ._render_qweb_html(
                "rental_deposit.action_report_rental_deposit_receipt", payment.ids
            )[0]
            .decode()
        )
        self.assertIn("Este recibo no es un comprobante fiscal.", html)
