# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date, datetime

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, freeze_time, tagged

from .common import WorksheetCase, make_company

RETAINED = r"^Esta hoja de trabajo se conserva hasta el 15/03/2037\.$"


@tagged("post_install", "-at_install")
class TestRetention(WorksheetCase):
    """Sections G and H: retention (L1) and the legal decisions."""

    def test_18_r9_r32_r34_legal_choice(self):
        """Test 18 (R9, R32-R34): C2 without L1 cannot activate templates;
        JEFE sets L1 = custom (refused without years, then accepted); one
        decision is kept, which JEFE can neither change nor delete."""
        company2 = make_company(self.env, "Otra Empresa Ejemplo SRL")
        self.user_jefe.write(
            {"company_ids": [(4, company2.id)], "company_id": company2.id}
        )
        template = self.env["fsm.worksheet.template"].create(
            {"name": "Plantilla C2", "company_id": company2.id}
        )
        with self.assertRaisesText(
            ValidationError,
            r"^Antes de activar plantillas, un responsable debe elegir el plazo "
            r"de conservación en Ajustes > Servicio de campo\.$",
        ):
            template.active = True
        jefe_company2 = company2.with_user(self.user_jefe).sudo()
        with self.assertRaisesText(
            ValidationError, r"^Indique los años y la norma que fija el plazo\.$"
        ):
            jefe_company2.write({"fsm_worksheet_retention": "custom"})
        with self.assertRaisesText(
            ValidationError, r"^Indique los años y la norma que fija el plazo\.$"
        ):
            jefe_company2.write(
                {
                    "fsm_worksheet_retention": "custom",
                    "fsm_worksheet_retention_years": 5,
                }
            )
        Decision = self.env["fsm.legal.decision"]
        self.assertFalse(Decision.search([("company_id", "=", company2.id)]))
        jefe_company2.write(
            {
                "fsm_worksheet_retention": "custom",
                "fsm_worksheet_retention_years": 5,
                "fsm_worksheet_retention_norm": "Norma interna de ejemplo",
            }
        )
        decision = Decision.search([("company_id", "=", company2.id)])
        self.assertEqual(len(decision), 1)
        self.assertEqual(decision.setting, "fsm_worksheet_retention")
        self.assertFalse(decision.old_value)
        self.assertEqual(decision.new_value, "custom")
        self.assertIn("5", decision.new_display)
        self.assertIn("Norma interna de ejemplo", decision.new_display)
        self.assertEqual(decision.user_id, self.user_jefe)
        self.assertEqual(decision.date, datetime(2027, 3, 15, 12, 0))
        self.assertIn("Ley 172-13", decision.sources_text)
        template.active = True
        as_jefe = decision.with_user(self.user_jefe)
        self.assertEqual(as_jefe.new_value, "custom")
        with self.assertRaises(AccessError):
            as_jefe.write({"note": "cambio"})
        with self.assertRaises(AccessError):
            as_jefe.unlink()
        with self.assertRaises(UserError):
            decision.sudo().unlink()
        # A change of the years alone is a decision too.
        jefe_company2.write({"fsm_worksheet_retention_years": 7})
        self.assertEqual(len(Decision.search([("company_id", "=", company2.id)])), 2)
        # No change, no decision.
        jefe_company2.write({"fsm_worksheet_retention_years": 7})
        self.assertEqual(len(Decision.search([("company_id", "=", company2.id)])), 2)
        with self.assertRaises(ValidationError):
            jefe_company2.write({"fsm_worksheet_retention_years": 51})

    def test_r32_r34_settings_screen(self):
        """R32, R34: the choice is made in the settings, with an optional
        note kept on the decision."""
        # Community lets only administrators save settings.
        self.user_jefe.group_ids = [(4, self.env.ref("base.group_system").id)]
        settings = Form(self.env["res.config.settings"].with_user(self.user_jefe))
        self.assertEqual(settings.fsm_worksheet_retention, "10")
        settings.fsm_worksheet_retention = "custom"
        settings.fsm_worksheet_retention_years = 12
        settings.fsm_worksheet_retention_norm = "Norma de prueba"
        settings.fsm_legal_decision_note = "Según la asesoría de enero"
        settings.save().execute()
        self.assertEqual(self.company.fsm_worksheet_retention, "custom")
        self.assertEqual(self.company.fsm_worksheet_retention_years, 12)
        decision = self.env["fsm.legal.decision"].search(
            [("company_id", "=", self.company.id)], limit=1
        )
        self.assertEqual(decision.old_value, "10")
        self.assertEqual(decision.note, "Según la asesoría de enero")
        self.assertEqual(decision.user_id, self.user_jefe)
        # The settings block is for managers, in Spanish.
        arch = self.env["res.config.settings"].get_view(view_type="form")["arch"]
        self.assertIn(
            "Decisiones legales de hojas de trabajo y jornada del técnico", arch
        )
        self.assertIn("Elija con el criterio de su asesor legal.", arch)

    def test_r34_initial_decision_of_common_data(self):
        """R34: the common data's L1 choice by JEFE is in the history."""
        decision = self.env["fsm.legal.decision"].search(
            [("company_id", "=", self.company.id)]
        )
        self.assertEqual(len(decision), 1)
        self.assertEqual(decision.new_value, "10")
        self.assertEqual(decision.user_id, self.user_jefe)
        self.assertIn("Ley 11-92", decision.sources_text)

    def test_19_r29_r31_r35_retention(self):
        """Test 19 (R29-R31, R35): O1 completed keeps its worksheet until
        2037-03-15; its photo cannot be deleted before; a later L1 change
        only reaches orders completed afterwards; after the date JEFE can
        delete."""
        self.answer_o1(q3="Dañado")
        photo = self.add_photo()
        self.complete(self.o1)
        self.assertEqual(self.o1.worksheet_id.retention_until, date(2037, 3, 15))
        with self.assertRaisesText(UserError, RETAINED):
            photo.with_user(self.user_jefe).unlink()
        self.company.with_user(self.user_jefe).sudo().write(
            {
                "fsm_worksheet_retention": "custom",
                "fsm_worksheet_retention_years": 5,
                "fsm_worksheet_retention_norm": "Norma interna de ejemplo",
            }
        )
        self.assertEqual(self.o1.worksheet_id.retention_until, date(2037, 3, 15))
        self.answer_o1(order=self.o2)
        self.complete(self.o2)
        self.assertEqual(self.o2.worksheet_id.retention_until, date(2032, 3, 15))
        with freeze_time("2037-03-16 12:00:00"):
            photo.with_user(self.user_jefe).unlink()
        self.assertFalse(photo.exists())

    def test_r30_nothing_deleted_before_the_date(self):
        """R30: the worksheet, its lines and its history are kept until the
        date, also for managers; sudo code may."""
        self.answer_o1()
        self.complete(self.o1)
        worksheet = self.o1.worksheet_id.with_user(self.user_jefe)
        with self.assertRaisesText(UserError, RETAINED):
            worksheet.unlink()
        with self.assertRaisesText(UserError, RETAINED):
            worksheet.line_ids[:1].unlink()
        with self.assertRaisesText(UserError, RETAINED):
            self.o1.with_user(self.user_jefe)._fsm_check_worksheet_retention()
        self.assertTrue(self.o1.worksheet_log_ids)
        # The history is read-only for everyone (R21) before any date.
        with self.assertRaises(AccessError):
            self.o1.worksheet_log_ids.with_user(self.user_jefe).unlink()
        # Code with sudo is not stopped.
        self.o1.worksheet_id.line_ids[:1].sudo().unlink()

    def test_r29_retention_needs_a_worksheet(self):
        """R29: an order without a worksheet gets no retention date and its
        completion is not blocked."""
        order = self.env["fsm.order"].create(
            {"name": "OS-0888", "location_id": self.loc_rosa.id}
        )
        self.complete(order)
        self.assertFalse(order.worksheet_id)

    def test_r31_manager_deletes_after_the_date(self):
        """R31: after the date a manager may delete the worksheet, with its
        answered lines; the history stays on the order."""
        self.answer_o1()
        self.complete(self.o1)
        worksheet = self.o1.worksheet_id
        with freeze_time("2037-03-16 12:00:00"):
            worksheet.with_user(self.user_jefe).unlink()
        self.assertFalse(worksheet.exists())
        self.assertEqual(len(self.o1.worksheet_log_ids), 3)
        self.assertFalse(self.o1.worksheet_log_ids.line_id)
