# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

from odoo.exceptions import AccessError
from odoo.tests import Form, freeze_time, tagged

from .common import DayCase, make_company


@tagged("post_install", "-at_install")
class TestOffice(DayCase):
    """Sections H2 and Q, and the clean-up of section "Data"."""

    def test_r34_decisions_of_l2_l3(self):
        """R34, R104, R106: each change of L2 and L3 is kept as a decision,
        with the sources shown for the new option; no default."""
        c2 = make_company(self.env, "Otra Empresa Ejemplo SRL")
        self.assertFalse(c2.fsm_day_location_mode)
        self.assertFalse(c2.fsm_day_signer_id_mode)
        self.assertEqual(c2.fsm_day_directions_app, "google")
        self.assertFalse(c2._fsm_day_setup_complete())
        Decision = self.env["fsm.legal.decision"]
        c2.with_user(self.user_jefe).sudo().write(
            {"fsm_day_location_mode": "none", "fsm_day_signer_id_mode": "name_id"}
        )
        decisions = Decision.search([("company_id", "=", c2.id)])
        by_setting = {d.setting: d for d in decisions}
        self.assertEqual(
            set(by_setting), {"fsm_day_location_mode", "fsm_day_signer_id_mode"}
        )
        location = by_setting["fsm_day_location_mode"]
        self.assertEqual(
            (location.old_value, location.new_value, location.user_id),
            (False, "none", self.user_jefe),
        )
        self.assertIn("Ley 172-13, art. 5, numeral 8", location.sources_text)
        signer = by_setting["fsm_day_signer_id_mode"]
        self.assertIn("art. 27, numeral 4", signer.sources_text)
        self.assertEqual(signer.new_display, "Nombre y número de cédula o pasaporte")
        with self.assertRaises(AccessError):
            location.with_user(self.user_jefe).write({"note": "x"})

    def test_r32_settings(self):
        """R32: the settings form writes L2 and L3 through the company."""
        # Community lets only administrators save settings.
        self.user_jefe.group_ids = [(4, self.env.ref("base.group_system").id)]
        form = Form(self.env["res.config.settings"].with_user(self.user_jefe))
        self.assertEqual(form.fsm_day_location_mode, "events")
        form.fsm_day_location_mode = "none"
        form.fsm_day_directions_app = "geo"
        form.save().execute()
        self.assertEqual(self.company.fsm_day_location_mode, "none")
        self.assertEqual(self.company.fsm_day_directions_app, "geo")
        self.assertEqual(
            self.env["fsm.legal.decision"]
            .search(
                [
                    ("company_id", "=", self.company.id),
                    ("setting", "=", "fsm_day_location_mode"),
                ],
                limit=1,
            )
            .new_value,
            "none",
        )
        arch = self.env["res.config.settings"].get_view(view_type="form")["arch"]
        self.assertIn("fsm_day_signer_id_mode", arch)

    def test_gc_changes(self):
        """Section "Data": applied changes older than 90 days and resolved
        rejected changes 90 days after resolution are deleted; unresolved
        rejected changes stay."""
        self.answer_all()
        self.o2.person_id = self.p_luis
        rejected = self.sync_one(self.answer(self.o2, self.q(1, self.o2), "yes"))
        Change = self.env["fsm.day.change"]
        applied = Change.search([("state", "=", "applied")])
        kept = Change.search([("client_id", "=", rejected["id"])])
        self.assertEqual(len(applied), 3)
        with freeze_time(datetime(2027, 6, 14)):
            Change._gc_fsm_day_changes()
            self.assertFalse(applied.exists())
            self.assertTrue(kept.exists())
            kept.with_user(self.user_marta)._fsm_day_resolve("Revisado")
        with freeze_time(datetime(2027, 9, 13)):
            Change._gc_fsm_day_changes()
            self.assertFalse(kept.exists())
        cron = self.env.ref("fieldservice_worker_day.ir_cron_fsm_day_change_gc")
        self.assertEqual(cron.interval_type, "days")

    def test_r102_views(self):
        """R102, R103: the order form, with the office's tabs, and the
        search filters load for a dispatcher."""
        arch = (
            self.env["fsm.order"]
            .with_user(self.user_marta)
            .get_view(view_type="form")["arch"]
        )
        for page in (
            "fsm_day_time_page",
            "fsm_day_material_page",
            "fsm_day_signature_page",
            "fsm_day_change_page",
            "fsm_day_checkpoint_page",
        ):
            self.assertIn(page, arch)
        search = self.env["fsm.order"].get_view(view_type="search")["arch"]
        self.assertIn("fsm_day_has_unapplied", search)
        self.assertIn("fsm_day_has_review", search)
