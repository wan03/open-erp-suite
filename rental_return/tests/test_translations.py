# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import RentalReturnCommon, local


@tagged("post_install", "-at_install")
class TestTranslations(RentalReturnCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_419")
        cls.env["ir.module.module"]._load_module_terms(
            ["rental_return"], ["es_419"], overwrite=True
        )

    def test_t27_es_po_complete(self):
        """T27 (R6): every term of the module's POT has a Spanish translation
        in es.po, none fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path("rental_return/i18n/es.po")).pofile
        pot = PoFileReader(file_path("rental_return/i18n/rental_return.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_t27_spanish_terms(self):
        """T27 (R6, section G): with the language es_419, the wizard's title
        is "Registrar devolución", R30's message and the main terms are in
        Spanish."""
        order, _rental = self._rental_ra()
        es = order.with_context(lang="es_419")
        self.assertEqual(es.action_rental_return()["name"], "Registrar devolución")
        self.assertEqual(
            es.action_rental_damage_loss()["name"], "Registrar daño o pérdida"
        )
        company = self.company.with_context(lang="es_419")
        company.with_user(self.user_acc).sudo().write(
            {"rental_tax_treatment_damage": False}
        )
        with self.assertRaises(UserError) as error:
            company._rental_check_legal_setting("damage")
        self.assertEqual(
            str(error.exception),
            "Falta elegir «Cargos por daños» en los ajustes de alquiler de "
            "Alquileres Ficticios del Caribe SRL. Solo un administrador contable "
            "puede elegirlo.",
        )
        Charge = self.env["rental.charge"].with_context(lang="es_419")
        states = dict(Charge.fields_get(["state"])["state"]["selection"])
        self.assertEqual(
            states,
            {
                "draft": "Por revisar",
                "confirmed": "Confirmado",
                "invoiced": "Facturado",
                "waived": "Condonado",
            },
        )
        kinds = dict(Charge.fields_get(["kind"])["kind"]["selection"])
        self.assertEqual(
            kinds,
            {"late": "Retraso", "damage": "Daño", "loss": "Pérdida", "other": "Otro"},
        )
        statuses = dict(
            self.env["sale.rental"]
            .with_context(lang="es_419")
            .fields_get(["return_status"])["return_status"]["selection"]
        )
        self.assertEqual(
            statuses,
            {
                "not_delivered": "Sin entregar",
                "out": "Fuera",
                "partial": "Devuelto en parte",
                "returned": "Devuelto",
                "closed_loss": "Cerrado con pérdida",
                "cancel": "Cancelado",
            },
        )
        group = self.env.ref("rental_return.group_rental_charge_manager")
        self.assertEqual(
            group.with_context(lang="es_419").name,
            "Alquiler: gestor de cargos y depósitos",
        )
        menu = self.env.ref("rental_return.menu_rental_overdue_returns")
        self.assertEqual(
            menu.with_context(lang="es_419").name, "Devoluciones atrasadas"
        )
        template = self.env.ref("rental_return.mail_template_rental_overdue")
        self.assertEqual(
            template.with_context(lang="es_419").name, "Aviso de devolución atrasada"
        )

    def test_r16_reminder_in_customer_language(self):
        """R16: the overdue email is in the customer's language."""
        self.customer.lang = "es_419"
        order, rental = self._rental_ra()
        with freeze_time(local("2027-03-04 07:00")):
            self.env["sale.rental"]._cron_send_overdue_reminders()
        message = rental.reminder_log_ids.mail_message_id
        self.assertIn("devolución", message.subject)
        self.assertIn("aún no", message.body)
