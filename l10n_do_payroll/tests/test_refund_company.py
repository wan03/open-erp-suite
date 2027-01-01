# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #340: the reversal of a Dominican payslip and its corrected payslip
belong to the payslip's company, with its numbering, journal, structure and
entry, when the payroll manager who makes them works in two companies with the
other one active."""

from odoo.tests import tagged

from .test_checks import DoCorrectionsCase


@tagged("post_install", "-at_install")
class TestRefundCompany(DoCorrectionsCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.other = cls.env["res.company"].create(
            {
                "name": "Otra Prueba SRL",
                "country_id": cls.env.ref("base.do").id,
                "currency_id": cls.env.ref("base.DOP").id,
            }
        )
        cls.env.user.company_ids |= cls.other
        Journal = cls.env["account.journal"]
        Journal.create(
            {
                "name": "Banco de la otra empresa",
                "code": "BNKB",
                "type": "bank",
                "company_id": cls.other.id,
            }
        )
        Journal.create(
            {
                "name": "Nómina de la otra empresa",
                "code": "NOMB",
                "type": "general",
                "company_id": cls.other.id,
            }
        )
        Sequence = cls.env["ir.sequence"]
        Sequence.create(
            {
                "name": "Volantes de la otra empresa",
                "code": "salary.slip",
                "prefix": "OTRA/",
                "padding": 3,
                "company_id": cls.other.id,
            }
        )
        cls.company._l10n_do_payroll_ensure_sequence()
        cls.prefix = Sequence.search(
            [("code", "=", "salary.slip"), ("company_id", "=", cls.company.id)],
            limit=1,
        ).prefix
        cls.manager.company_ids |= cls.other
        cls.manager.company_id = cls.other

    def in_other_company(self, records):
        """``records`` as the payroll manager, working in both companies with
        the other one active."""
        return records.with_user(self.manager).with_context(
            allowed_company_ids=[self.other.id, self.company.id]
        )

    def assertInCompany(self, slip):
        self.assertEqual(slip.company_id, self.company)
        self.assertTrue(slip.number.startswith(self.prefix), slip.number)
        self.assertFalse(slip.number.startswith("OTRA/"), slip.number)
        self.assertEqual(slip.journal_id, self.journal)
        self.assertEqual(slip.struct_id.company_id, self.company)
        self.assertTrue(slip.move_id)
        self.assertEqual(slip.move_id.company_id, self.company)
        self.assertEqual(slip.move_id.journal_id, self.journal)
        self.assertEqual(slip.move_id.ref, slip.number)

    def test_reversal_and_correction_in_payslip_company(self):
        slip = self.confirmed_with_wrong_wage()
        wizard = (
            self.in_other_company(self.env["l10n_do.payroll.payslip.reverse"])
            .with_context(active_model="hr.payslip", active_id=slip.id)
            .create({"reason": "Salario incorrecto"})
        )
        wizard.action_reverse()
        refund = slip.refunded_id
        self.assertTrue(refund.credit_note)
        self.assertEqual(refund.state, "done")
        self.assertInCompany(refund)
        self.assertEqual(refund.struct_id, slip.struct_id)
        self.assertFalse(refund.payslip_run_id)
        self.assertEqual(
            sorted(
                (x.account_id.code, x.debit, x.credit) for x in slip.move_id.line_ids
            ),
            sorted(
                (x.account_id.code, x.credit, x.debit) for x in refund.move_id.line_ids
            ),
            "the refund's entry is the mirror of the original's",
        )

        self.ana.version_id.wage = 60000.0
        action = self.in_other_company(slip).action_l10n_do_create_correction()
        corrected = self.in_other_company(self.env["hr.payslip"]).browse(
            action["res_id"]
        )
        self.assertEqual(corrected.company_id, self.company)
        self.assertEqual(corrected.journal_id, self.journal)
        self.assertEqual(corrected.struct_id, slip.struct_id)
        corrected.compute_sheet()
        corrected.action_payslip_done()
        self.assertInCompany(corrected)
