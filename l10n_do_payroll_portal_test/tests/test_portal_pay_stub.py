# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 43 of specs/payroll_payment_batch.md (R58, with
l10n_do_payroll I9): the Dominican pay stub downloaded from the portal."""

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.l10n_do_payroll.tests.common import DoPayrollData

ANA = "ana.portal@prueba.example"
LANG = "es_DO"


@tagged("post_install", "-at_install")
class TestPortalPayStub(DoPayrollData, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_company()
        cls._users()
        cls._setup_people()
        cls._spanish()
        cls.env["ir.module.module"]._load_module_terms(
            ["payroll_portal"], [LANG], overwrite=True
        )
        # With `website` installed, portal pages use only the website's
        # languages.
        website = cls.env.ref("website.default_website", raise_if_not_found=False)
        if website:
            website.language_ids |= cls.env["res.lang"]._lang_get(LANG)
        cls.ana_user = new_test_user(
            cls.env,
            login=ANA,
            name="Ana Ficticia Pérez",
            groups="base.group_portal",
            lang=LANG,
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.ana.user_id = cls.ana_user
        cls.company.payroll_portal_report_id = cls.env.ref(
            "l10n_do_payroll.report_volante_pago"
        )

    def test_43_pay_stub(self):
        """Test 43 (R58): with the report set to "Volante de pago", Ana's March
        2026 PDF from the portal is the Dominican pay stub: its title, her net
        pay 52,967.35, and not the employer's SFS 4,254.00."""
        slip = self.payslip(self.ana, 2026, 3)
        self.assertAmounts(slip, {"DO_NETO": 52967.35, "DO_SFS_PAT": 4254.00})
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")
        self.authenticate(ANA, ANA)
        response = self.url_open(f"/my/payslips/{slip.id}/pdf?download=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/pdf")
        # Tests render the report as HTML (Community does not call wkhtmltopdf
        # in tests); the content is the report's all the same.
        body = response.content.decode()
        self.assertIn("Volante de pago", body)
        self.assertIn("52,967.35", body)
        self.assertNotIn("4,254.00", body)
        self.assertIn("Ana Ficticia Pérez", body)
