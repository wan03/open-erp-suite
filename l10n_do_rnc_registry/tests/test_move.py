from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from .common import RncCommon
from .fixtures import L1, L2, csv_zip


@freeze_time("2026-11-30 12:00:00")
@tagged("post_install", "-at_install")
class TestMove(RncCommon, AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("do")
    def setUpClass(cls):
        super().setUpClass()
        cls.do = cls.env.ref("base.do")
        cls.company = cls.company_data["company"]
        cls.company.with_context(no_vat_validation=True).write(
            {
                "name": "Compradora Ficticia SRL",
                "vat": "199000099",
                "country_id": cls.do.id,
            }
        )
        cls.company_2 = cls.setup_other_company(name="Segunda Ficticia SRL")["company"]
        cls.company_2.with_context(no_vat_validation=True).write(
            {
                "name": "Segunda Ficticia SRL",
                "vat": "199000137",
                "country_id": cls.do.id,
            }
        )
        Partner = cls.env["res.partner"].with_context(no_vat_validation=True)
        cls.partners = {
            number: Partner.create(
                {"name": f"Socio {number}", "vat": number, "country_id": cls.do.id}
            )
            for number in (
                "199000005",
                "199000013",
                "199000021",
                "199000031",
                "199000064",
                "99900000037",
                "99900000029",
            )
        }

    def load_l1(self):
        run = self.upload(csv_zip(L1))
        self.assertEqual(run.state, "done", run.message)

    def move(self, number, move_type="in_invoice", company=None, date="2026-11-20"):
        company = company or self.company
        return self.init_invoice(
            move_type,
            partner=self.partners[number],
            invoice_date=date,
            amounts=[100.0],
            company=company,
        )

    def test_at24_vendor_bill_banners(self):
        """AT-24 (R61, R62, R65): banners on vendor bills."""
        self.load_l1()
        cese = self.move("199000031")
        self.assertEqual(cese.l10n_do_rnc_banner_level, "warning")
        for text in ("Socio 199000031", "199000031", "CESE TEMPORAL", "28/11/2026"):
            self.assertIn(text, cese.l10n_do_rnc_banner)
        self.assertIn("may not issue NCF", cese.l10n_do_rnc_banner)
        self.assertEqual(cese.l10n_do_rnc_entry_id, self.entry("199000031"))
        action = cese.action_l10n_do_rnc_open_entry()
        self.assertEqual(action["res_id"], self.entry("199000031").id)
        gamma = self.move("199000021")
        self.assertEqual(gamma.l10n_do_rnc_banner_level, "danger")
        self.assertIn("may not issue NCF", gamma.l10n_do_rnc_banner)
        unknown = self.move("199000064")
        self.assertIn("not in DGII's list", unknown.l10n_do_rnc_banner)
        cedula = self.move("99900000037")
        self.assertIn("without being a taxpayer", cedula.l10n_do_rnc_banner)
        self.assertFalse(self.move("199000005").l10n_do_rnc_banner)
        # R5, R61: not for a company outside the Dominican Republic.
        self.company_2.country_id = self.env.ref("base.us")
        self.assertFalse(
            self.move("199000021", company=self.company_2).l10n_do_rnc_banner
        )

    def test_at25_customer_invoice_banners(self):
        """AT-25 (R63): customer invoices."""
        self.load_l1()
        self.assertFalse(self.move("99900000037", "out_invoice").l10n_do_rnc_banner)
        self.assertTrue(self.move("199000064", "out_invoice").l10n_do_rnc_banner)
        self.assertIn(
            "SUSPENDIDO", self.move("99900000029", "out_invoice").l10n_do_rnc_banner
        )
        self.assertFalse(self.move("199000005", "out_invoice").l10n_do_rnc_banner)

    def test_at26_posting_policy(self):
        """AT-26 (R66, R67): the posting policy is per company."""
        self.load_l1()
        bill = self.move("199000021")
        bill.action_post()
        self.assertEqual(bill.state, "posted")
        note = bill.message_ids.filtered(lambda m: "DADO DE BAJA" in (m.body or ""))
        self.assertTrue(note)
        self.assertIn("28/11/2026", note[0].body)
        # Customer documents get no note.
        invoice = self.move("199000021", "out_invoice")
        invoice.action_post()
        self.assertFalse(
            invoice.message_ids.filtered(lambda m: "DADO DE BAJA" in (m.body or ""))
        )
        self.company.l10n_do_rnc_post_policy = "refuse_closed"
        gamma = self.move("199000021")
        with self.assertRaises(UserError) as caught:
            gamma.action_post()
        self.assertIn("199000021", str(caught.exception))
        self.assertIn("DADO DE BAJA", str(caught.exception))
        beta = self.move("199000013")
        beta.action_post()
        self.assertEqual(beta.state, "posted")
        self.company.l10n_do_rnc_post_policy = "refuse_inactive"
        gamma2, beta2 = self.move("199000021"), self.move("199000013")
        with self.assertRaises(UserError) as caught:
            (gamma2 + beta2).action_post()
        self.assertIn("199000021", str(caught.exception))
        self.assertIn("199000013", str(caught.exception))
        self.assertEqual((gamma2 + beta2).mapped("state"), ["draft", "draft"])
        for policy in ("warn", "refuse_closed", "refuse_inactive"):
            self.company.l10n_do_rnc_post_policy = policy
            unknown = self.move("199000064")
            unknown.action_post()
            self.assertEqual(unknown.state, "posted")
        self.company.l10n_do_rnc_post_policy = "refuse_closed"
        other = self.move("199000021", company=self.company_2)
        other.action_post()
        self.assertEqual(other.state, "posted")

    def test_at27_stale_and_not_loaded(self):
        """AT-27 (R53, R64): stale banner; nothing when not loaded."""
        self.company.l10n_do_rnc_post_policy = "refuse_inactive"
        empty = self.move("199000013")
        self.assertFalse(empty.l10n_do_rnc_banner)
        empty.action_post()
        self.assertEqual(empty.state, "posted")
        self.load_l1()
        self.icp.set_param("l10n_do_rnc_registry.stale_days", "1")
        banner = self.move("199000013").l10n_do_rnc_banner
        self.assertIn("list of 28/11/2026", banner)
        self.assertIn("old", banner)

    def test_at28_status_changed_after_document(self):
        """AT-28 (R68): the current status, and a note when it changed after
        the document."""
        with freeze_time("2026-12-14 12:00:00"):
            self.load_l1()
            beta = self.move("199000013", date="2026-11-30")
            beta.action_post()
            run = self.upload(csv_zip(L2, when=(2026, 12, 5, 5, 0, 0)))
            self.assertEqual(run.state, "done", run.message)
            self.env.invalidate_all()
            self.assertFalse(beta.l10n_do_rnc_banner)
            l3 = [
                r[:4] + ("SUSPENDIDO",) + r[5:] if r[0] == "199000005" else r
                for r in L2
            ]
            run = self.upload(csv_zip(l3, when=(2026, 12, 12, 5, 0, 0)))
            self.assertEqual(run.state, "done", run.message)
            alfa = self.move("199000005", date="2026-12-01")
            self.assertIn("12/12/2026", alfa.l10n_do_rnc_banner)
            self.assertIn("after", alfa.l10n_do_rnc_banner)
