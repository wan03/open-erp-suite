# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

from odoo.addons.l10n_do_bank_payment_file.bank_directory import BANK_DIRECTORY
from odoo.addons.l10n_do_bank_payment_file.models.res_bank import is_valid_routing

MODULE = "l10n_do_bank_payment_file"


@tagged("post_install", "-at_install")
class TestBankDirectory(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.do = cls.env.ref("base.do")

    def _directory_banks(self):
        imd = self.env["ir.model.data"].search(
            [("module", "=", MODULE), ("model", "=", "res.bank")]
        )
        return self.env["res.bank"].browse(imd.mapped("res_id"))

    def test_at01_directory_loaded(self):
        """AT-1 (R5, R6, R8, R10): the 48 institutions of Appendix A are loaded
        with their BIC, routing number, LBTR code and country."""
        banesco = self.env.ref(f"{MODULE}.bank_banesco")
        self.assertEqual(banesco.bic, "BANSDOSDXXX")
        self.assertEqual(banesco.l10n_do_ach_routing, "111023280")
        self.assertEqual(banesco.l10n_do_lbtr_code, "BANSDOSDXXXX")
        self.assertEqual(banesco.country, self.do)
        self.assertTrue(banesco._l10n_do_is_banesco())
        fihogar = self.env.ref(f"{MODULE}.bank_fihogar")
        self.assertFalse(fihogar.bic)
        self.assertEqual(fihogar.l10n_do_lbtr_code, "AHCG0DOS3XXX")
        self.assertFalse(self.env.ref(f"{MODULE}.bank_bonao").l10n_do_ach_routing)
        banks = self._directory_banks()
        self.assertEqual(len(banks), 48)
        self.assertEqual(len(BANK_DIRECTORY), 48)
        self.assertEqual(banks.country, self.do)
        routings = [b.l10n_do_ach_routing for b in banks if b.l10n_do_ach_routing]
        self.assertEqual(len(routings), 26)
        for routing in routings:
            self.assertTrue(is_valid_routing(routing), routing)
        # Banco Múltiple Activo's routing, from the April 2026 template (R6).
        self.assertTrue(is_valid_routing("253113210"))
        for row in BANK_DIRECTORY:
            bank = self.env.ref(f"{MODULE}.bank_{row['key']}")
            self.assertEqual(bank.name, row["name"])
            self.assertEqual(bank.bic or False, row["bic"] or False)
            self.assertEqual(bank.l10n_do_ach_routing or False, row["routing"] or False)
            self.assertEqual(bank.l10n_do_lbtr_code, row["lbtr"])

    def test_at02_routing_and_lbtr_checks(self):
        """AT-2 (R6, R7): the routing number's check digit and shape, and the
        LBTR code's characters and length, are checked on save."""
        bank = self.env["res.bank"].create({"name": "Banco de prueba"})
        bank.l10n_do_ach_routing = "101010708"
        for value in ("101010709", "10101070", "10101070A", "1010107080"):
            with self.subTest(routing=value):
                with self.assertRaises(ValidationError) as error:
                    bank.l10n_do_ach_routing = value
                self.assertIn("Banco de prueba", str(error.exception))
                self.assertIn(value, str(error.exception))
        bank.l10n_do_ach_routing = False
        bank.l10n_do_lbtr_code = "bcbhdosdxxxx"
        self.assertEqual(bank.l10n_do_lbtr_code, "BCBHDOSDXXXX")
        other = self.env["res.bank"].create(
            {"name": "Otro banco", "l10n_do_lbtr_code": "abcdos1xxxxx"}
        )
        self.assertEqual(other.l10n_do_lbtr_code, "ABCDOS1XXXXX")
        for value in ("BCBH-DOSD", "BCBHDOSDXXXXX", "BCBH DOSD"):
            with self.subTest(lbtr=value):
                with self.assertRaises(ValidationError):
                    bank.l10n_do_lbtr_code = value
        with self.assertRaises(ValidationError):
            self.env["res.bank"].create({"name": "Malo", "l10n_do_ach_routing": "123"})

    def test_at03_no_duplicates(self):
        """AT-3 (R9): existing banks are matched by the first 8 characters of
        their BIC; their empty fields are filled, set values kept, and the
        directory's XML id is given to them. A second load changes nothing."""
        Bank = self.env["res.bank"]
        imd = self.env["ir.model.data"].search(
            [
                ("module", "=", MODULE),
                ("name", "in", ("bank_popular", "bank_bhd")),
            ]
        )
        # The state "before install": the directory's two banks do not exist.
        directory = Bank.browse(imd.mapped("res_id"))
        imd.unlink()
        directory.unlink()
        # A bank of another country with the same BIC start is not matched.
        abroad = Bank.create(
            {
                "name": "Popular abroad",
                "bic": "BPDODOSX",
                "country": self.env.ref("base.us").id,
            }
        )
        mine = Bank.create({"name": "Popular (mi banco)", "bic": "BPDODOSX"})
        old_bhd = Bank.create(
            {
                "name": "BHD viejo",
                "bic": "BCBHDOSDXXX",
                "l10n_do_ach_routing": "101012308",
            }
        )
        Bank._l10n_do_load_bank_directory()
        self.assertEqual(self.env.ref(f"{MODULE}.bank_popular"), mine)
        self.assertEqual(mine.l10n_do_ach_routing, "101010708")
        self.assertEqual(mine.l10n_do_lbtr_code, "BPDODOSXXXXX")
        self.assertEqual(mine.country, self.do)
        self.assertEqual(mine.name, "Popular (mi banco)")
        self.assertEqual(mine.bic, "BPDODOSX")
        self.assertEqual(
            Bank.search([("bic", "=ilike", "BPDODOSX%")]), mine | abroad
        )
        self.assertFalse(abroad.l10n_do_ach_routing)
        self.assertEqual(self.env.ref(f"{MODULE}.bank_bhd"), old_bhd)
        self.assertEqual(old_bhd.l10n_do_ach_routing, "101012308")
        self.assertEqual(old_bhd.l10n_do_lbtr_code, "BCBHDOSDXXXX")
        self.assertEqual(old_bhd.name, "BHD viejo")
        # A value the user changed is never overwritten.
        banesco = self.env.ref(f"{MODULE}.bank_banesco")
        banesco.l10n_do_lbtr_code = "BANSDOSDXXX"
        fields_ = ["name", "bic", "country", "l10n_do_ach_routing", "l10n_do_lbtr_code"]
        before = Bank.with_context(active_test=False).search([]).read(fields_)
        imd_before = self.env["ir.model.data"].search_count([("module", "=", MODULE)])
        Bank._l10n_do_load_bank_directory()
        after = Bank.with_context(active_test=False).search([]).read(fields_)
        self.assertEqual(before, after)
        self.assertEqual(
            self.env["ir.model.data"].search_count([("module", "=", MODULE)]),
            imd_before,
        )
        self.assertEqual(banesco.l10n_do_lbtr_code, "BANSDOSDXXX")

    def test_r09_xmlid_bank_filled(self):
        """R9: a directory bank whose fields the user emptied gets them back;
        a deleted directory bank is created again."""
        bonao = self.env.ref(f"{MODULE}.bank_bonao")
        bonao.write({"l10n_do_lbtr_code": False, "country": False})
        atlas = self.env.ref(f"{MODULE}.bank_atlas")
        atlas.unlink()
        self.env["res.bank"]._l10n_do_load_bank_directory()
        self.assertEqual(bonao.l10n_do_lbtr_code, "ABHRDOS2XXXX")
        self.assertEqual(bonao.country, self.do)
        new_atlas = self.env.ref(f"{MODULE}.bank_atlas")
        self.assertTrue(new_atlas.exists())
        self.assertEqual(new_atlas.l10n_do_lbtr_code, "AHCADOS1XXXX")

    def test_at04_banesco_identification(self):
        """AT-4 (R10): a bank is Banesco by its routing number or its BIC."""
        Bank = self.env["res.bank"]
        by_routing = Bank.create({"name": "A", "l10n_do_ach_routing": "111023280"})
        by_bic = Bank.create({"name": "B", "bic": "BANSDOSD"})
        other = Bank.create({"name": "C", "bic": "BANSPAMA"})
        self.assertTrue(by_routing._l10n_do_is_banesco())
        self.assertTrue(by_bic._l10n_do_is_banesco())
        self.assertFalse(other._l10n_do_is_banesco())
        self.assertFalse(Bank._l10n_do_is_banesco())

    def test_r11_search(self):
        """R11: banks can be found by routing number and LBTR code."""
        Bank = self.env["res.bank"]
        self.assertEqual(
            Bank.search([("l10n_do_ach_routing", "=", "101010708")]),
            self.env.ref(f"{MODULE}.bank_popular"),
        )
        self.assertEqual(
            Bank.search([("l10n_do_lbtr_code", "ilike", "BCBHDOSD")]),
            self.env.ref(f"{MODULE}.bank_bhd"),
        )
        arch = Bank.get_view(view_type="search")["arch"]
        self.assertIn('name="l10n_do_ach_routing"', arch)
        self.assertIn('name="l10n_do_lbtr_code"', arch)
        form = Bank.get_view(view_type="form")["arch"]
        self.assertIn('name="l10n_do_ach_routing"', form)
        self.assertIn('name="l10n_do_lbtr_code"', form)
