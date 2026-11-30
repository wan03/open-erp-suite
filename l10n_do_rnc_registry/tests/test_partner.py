from freezegun import freeze_time

from odoo.tests import Form, tagged
from odoo.tools import html2plaintext

from .common import RncCommon
from .fixtures import L1, L2, T1_LINES, csv_zip, txt_zip

NOT_ACTIVE = ("inactive", "closed", "other")


@freeze_time("2026-11-30 12:00:00")
@tagged("post_install", "-at_install")
class TestPartner(RncCommon):
    @staticmethod
    def panel(partner):
        return html2plaintext(partner.l10n_do_rnc_panel or "")

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.do = cls.env.ref("base.do")
        cls.Partner = cls.env["res.partner"].with_context(no_vat_validation=True)

    def partner(self, vat, name="Prueba", country=True, **values):
        return self.Partner.create(
            {
                "name": name,
                "vat": vat,
                "country_id": self.do.id if country is True else country,
                **values,
            }
        )

    def load_l1(self):
        run = self.upload(csv_zip(L1))
        self.assertEqual(run.state, "done", run.message)
        return run

    def test_r7_partner_number(self):
        """R7: digits of the vat for DO or no country; children use the
        commercial partner's number."""
        parent = self.partner("1-99-00000-5", is_company=True)
        child = self.Partner.create({"name": "Contacto", "parent_id": parent.id})
        self.assertEqual(parent.l10n_do_rnc_number, "199000005")
        self.assertEqual(child.l10n_do_rnc_number, "199000005")
        self.assertEqual(
            self.partner("199000005", country=False).l10n_do_rnc_number, "199000005"
        )
        spain = self.partner("199000005", country=self.env.ref("base.es").id)
        self.assertFalse(spain.l10n_do_rnc_number)

    def test_at19_registered_name_differs(self):
        """AT-19 (R56): Use registered name, with a chatter note."""
        self.load_l1()
        alfa = self.partner("199000005", "Alfa")
        self.assertTrue(alfa.l10n_do_rnc_name_differs)
        self.assertIn("ALFA PRUEBA SRL", alfa.l10n_do_rnc_panel)
        alfa.action_l10n_do_rnc_use_registered_name()
        self.assertEqual(alfa.name, "ALFA PRUEBA SRL")
        self.assertFalse(alfa.l10n_do_rnc_name_differs)
        note = alfa.message_ids[0].body
        self.assertIn("Alfa", note)
        self.assertIn("28/11/2026", note)
        # Same as the legal name apart from case, accents and spaces.
        self.assertFalse(
            self.partner("199000005", "alfa  prueba srl").l10n_do_rnc_name_differs
        )
        run = self.upload(txt_zip(T1_LINES))
        run.action_apply_anyway()
        self.process()
        self.assertEqual(run.state, "done", run.message)
        ferreteria = self.partner("199000005", "Ferreteria Alfa")
        self.assertFalse(ferreteria.l10n_do_rnc_name_differs)

    def test_r55_onchange_fills_empty_name_only(self):
        """R54, R55: typing the Tax ID fills an empty name, never a typed one."""
        self.load_l1()
        with Form(self.env["res.partner"]) as form:
            form.vat = "199000005"
            self.assertEqual(form.name, "ALFA PRUEBA SRL")
            self.assertIn("ACTIVO", form.l10n_do_rnc_panel)
            self.assertFalse(form.country_id)
        with Form(self.env["res.partner"]) as form:
            form.name = "Mi Nombre"
            form.vat = "199000005"
            self.assertEqual(form.name, "Mi Nombre")
            self.assertTrue(form.l10n_do_rnc_name_differs)

    def test_at20_panels(self):
        """AT-20 (R57): the panel by case."""
        self.load_l1()
        alfa = self.partner("199000005")
        self.assertEqual(alfa.l10n_do_rnc_badge, "success")
        for text in ("ACTIVO", "NORMAL", "15/03/2010", "28/11/2026", "FERRETERÍA"):
            self.assertIn(text, alfa.l10n_do_rnc_panel)
        self.assertNotIn("old list", alfa.l10n_do_rnc_panel)
        beta = self.partner("199000013")
        self.assertEqual(beta.l10n_do_rnc_badge, "warning")
        self.assertIn("SUSPENDIDO", beta.l10n_do_rnc_panel)
        self.assertEqual(self.partner("199000021").l10n_do_rnc_badge, "danger")
        self.assertIn(
            "Not in DGII's taxpayer list of 28/11/2026",
            self.panel(self.partner("199000064")),
        )
        cedula = self.panel(self.partner("99900000037"))
        self.assertIn("Not in DGII's taxpayer list of 28/11/2026", cedula)
        self.assertIn("without being a taxpayer", cedula)
        wrong = self.panel(self.partner("199000006", country=False))
        self.assertIn("check digit of this RNC is wrong", wrong)
        short = self.panel(self.partner("12345", country=False))
        self.assertIn("An RNC has 9 digits and a cédula 11", short)
        spain = self.partner("199000005", country=self.env.ref("base.es").id)
        self.assertFalse(spain.l10n_do_rnc_panel)
        self.assertEqual(spain.l10n_do_rnc_status_group, "not_checked")

    def test_at21_status_follows_registry_and_filters(self):
        """AT-21 (R42, R44, R58): status read from the registry; filters."""
        self.load_l1()
        partners = {
            number: self.partner(number)
            for number in (
                "199000013",
                "199000021",
                "199000031",
                "199000005",
                "199000064",
            )
        }
        p = partners["199000013"]
        self.assertEqual(p.l10n_do_rnc_status_group, "inactive")
        ids = [x.id for x in partners.values()]
        not_active = self.Partner.search(
            [("id", "in", ids), ("l10n_do_rnc_status_group", "in", NOT_ACTIVE)]
        )
        self.assertEqual(
            sorted(not_active.mapped("vat")), ["199000013", "199000021", "199000031"]
        )
        not_listed = self.Partner.search(
            [("id", "in", ids), ("l10n_do_rnc_status_group", "=", "not_listed")]
        )
        self.assertEqual(not_listed, partners["199000064"])
        active = self.Partner.search(
            [("id", "in", ids), ("l10n_do_rnc_status_group", "=", "active")]
        )
        self.assertEqual(active, partners["199000005"])
        run = self.upload(csv_zip(L2, when=(2026, 12, 5, 5, 0, 0)))
        self.assertEqual(run.state, "done", run.message)
        self.env.invalidate_all()
        self.assertEqual(p.l10n_do_rnc_status_group, "active")
        self.assertIn("ACTIVO", p.l10n_do_rnc_panel)
        gamma = partners["199000021"]
        self.assertEqual(gamma.l10n_do_rnc_status_group, "not_listed")
        self.assertIn("Not in DGII's current list since 05/12/2026", self.panel(gamma))
        self.assertIn("DADO DE BAJA", self.panel(gamma))

    def test_at22_registry_not_loaded(self):
        """AT-22 (R53): with an empty registry, no panel and no filter hits."""
        partner = self.partner("199000064")
        self.assertFalse(partner.l10n_do_rnc_panel)
        self.assertEqual(partner.l10n_do_rnc_status_group, "not_checked")
        self.assertFalse(
            self.Partner.search(
                [
                    ("id", "=", partner.id),
                    ("l10n_do_rnc_status_group", "=", "not_listed"),
                ]
            )
        )
        self.assertEqual(
            self.Partner.search(
                [
                    ("id", "=", partner.id),
                    ("l10n_do_rnc_status_group", "=", "not_checked"),
                ]
            ),
            partner,
        )

    def test_at23_create_keeps_name(self):
        """AT-23 (R59): records created by code get no name filling."""
        self.load_l1()
        partner = self.env["res.partner"].create({"vat": "199000005", "name": "X"})
        self.assertEqual(partner.name, "X")
        self.assertIn("ALFA PRUEBA SRL", partner.l10n_do_rnc_panel)

    def test_r53_stale_panel(self):
        """R53, R57: a stale registry says the list is old."""
        self.load_l1()
        self.icp.set_param("l10n_do_rnc_registry.stale_days", "1")
        self.assertIn("old list", self.partner("199000005").l10n_do_rnc_panel)
