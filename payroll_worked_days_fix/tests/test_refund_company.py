# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Issue #340 (from #331, question 2): a refund belongs to the company of the
payslip it refunds, whichever company the user who makes it is working in.

A payroll manager works in two companies, "Prueba Nómina SRL" (the payslip's)
and "Otra Prueba SRL", with the other one active. The refund, its number, its
structure, its run, its entry and who can see it all follow the payslip's
company."""

import logging
from datetime import date

from odoo import Command
from odoo.tests import new_test_user, tagged

from ..hooks import report_foreign_refunds
from ..models.hr_payslip import OFF
from .common import PayrollFixCase


@tagged("post_install", "-at_install")
class TestRefundCompany(PayrollFixCase):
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
        cls.env.user.company_ids |= cls.company | cls.other
        cls.has_accounting = "journal_id" in cls.env["hr.payslip"]._fields
        if cls.has_accounting:
            Journal = cls.env["account.journal"]
            # account_payment_base_oca, when installed, wants a bank journal in
            # each company.
            for company, code in ((cls.company, "BNKA"), (cls.other, "BNKB")):
                Journal.create(
                    {
                        "name": f"Banco {company.name}",
                        "code": code,
                        "type": "bank",
                        "company_id": company.id,
                    }
                )
            cls.journal = Journal.search(
                [("type", "=", "general"), ("company_id", "=", cls.company.id)],
                limit=1,
            )
            cls.other_journal = Journal.create(
                {
                    "name": "Nómina de la otra empresa",
                    "code": "NOMB",
                    "type": "general",
                    "company_id": cls.other.id,
                }
            )
        # Each company numbers its payslips with its own sequence.
        Sequence = cls.env["ir.sequence"]
        for company, prefix in ((cls.company, "NOMA/"), (cls.other, "NOMB/")):
            Sequence.create(
                {
                    "name": f"Volantes de {company.name}",
                    "code": "salary.slip",
                    "prefix": prefix,
                    "padding": 3,
                    "company_id": company.id,
                }
            )
        cls.groups = "base.group_user,payroll.group_payroll_manager"
        if cls.has_accounting:
            # payroll_account posts the entry as the user who confirms.
            cls.groups += ",account.group_account_invoice"
        cls.manager = new_test_user(
            cls.env,
            login="nomina_dos_empresas",
            name="Gerente en dos empresas",
            groups=cls.groups,
            company_id=cls.other.id,
            company_ids=[Command.set((cls.company | cls.other).ids)],
        )
        cls.manager_here = cls._manager("nomina_empresa_a", cls.company)
        cls.manager_there = cls._manager("nomina_empresa_b", cls.other)
        cls.pay_run = cls.env["hr.payslip.run"].create(
            {
                "name": "Marzo 2026",
                "company_id": cls.company.id,
                "date_start": date(2026, 3, 1),
                "date_end": date(2026, 3, 31),
            }
        )
        cls.payslip = cls._confirmed_payslip()

    @classmethod
    def _manager(cls, login, company):
        return new_test_user(
            cls.env,
            login=login,
            name=f"Gerente de {company.name}",
            groups=cls.groups,
            company_id=company.id,
            company_ids=[Command.set(company.ids)],
        )

    @classmethod
    def _confirmed_payslip(cls):
        """Ana's March 2026 payslip, in its run, confirmed in its company."""
        values = {
            "employee_id": cls.ana.id,
            "company_id": cls.company.id,
            "contract_id": cls.version.id,
            "struct_id": cls.structure.id,
            "payslip_run_id": cls.pay_run.id,
            "date_from": date(2026, 3, 1),
            "date_to": date(2026, 3, 31),
        }
        if cls.has_accounting:
            values["journal_id"] = cls.journal.id
            cls._accounts()
        payslip = cls.env["hr.payslip"].create(values)
        payslip.compute_sheet()
        payslip.action_payslip_done()
        return payslip

    @classmethod
    def _accounts(cls):
        """With payroll_account: the salary rule posts to accounts of the
        payslip's company only (its accounts depend on the company)."""
        Account = cls.env["account.account"]
        cls.expense = Account.create(
            {
                "name": "Sueldos de prueba",
                "code": "610001",
                "account_type": "expense",
                "company_ids": [Command.set(cls.company.ids)],
            }
        )
        cls.payable = Account.create(
            {
                "name": "Sueldos por pagar de prueba",
                "code": "210001",
                "account_type": "liability_current",
                "company_ids": [Command.set(cls.company.ids)],
            }
        )
        rule = cls.structure.rule_ids.with_company(cls.company)
        rule.write({"account_debit": cls.expense.id, "account_credit": cls.payable.id})

    def _refund_in_other_company(self, **context):
        """The manager, working in both companies with the other one active,
        refunds the payslip."""
        self.payslip.with_user(self.manager).with_context(
            allowed_company_ids=[self.other.id, self.company.id], **context
        ).refund_sheet()
        return self.payslip.refunded_id

    def test_refund_belongs_to_payslip_company(self):
        """The refund made while the other company is active belongs to the
        payslip's company, and is confirmed."""
        refund = self._refund_in_other_company()
        self.assertTrue(refund.credit_note)
        self.assertEqual(refund.state, "done")
        self.assertEqual(refund.company_id, self.company)

    def test_refund_number_from_payslip_company(self):
        """The refund takes its number from the sequence of the payslip's
        company, not from the other company's."""
        self.assertTrue(self.payslip.number.startswith("NOMA/"))
        refund = self._refund_in_other_company()
        self.assertTrue(refund.number.startswith("NOMA/"), refund.number)
        self.assertNotEqual(refund.number, self.payslip.number)

    def test_refund_structure_and_run(self):
        """The refund keeps the payslip's structure, which belongs to the
        payslip's company, and joins no run: payroll does not copy the run,
        so the refund is in no run of either company."""
        refund = self._refund_in_other_company()
        self.assertEqual(refund.struct_id, self.structure)
        self.assertEqual(refund.struct_id.company_id, refund.company_id)
        self.assertFalse(refund.payslip_run_id)
        self.assertEqual(self.pay_run.slip_ids, self.payslip)

    def test_refund_entry_in_payslip_company(self):
        """With payroll_account: the refund's journal and entry belong to the
        payslip's company, on its accounts, the mirror of the payslip's."""
        if not self.has_accounting:
            self.skipTest("payroll_account is not installed: payslips post no entry")
        refund = self._refund_in_other_company()
        self.assertEqual(refund.journal_id, self.journal)
        self.assertTrue(self.payslip.move_id)
        self.assertTrue(refund.move_id, "the refund posts its entry")
        self.assertEqual(refund.move_id.company_id, self.company)
        self.assertEqual(refund.move_id.journal_id, self.journal)
        self.assertEqual(refund.move_id.ref, refund.number)
        self.assertEqual(
            sorted(
                (line.account_id.code, line.debit, line.credit)
                for line in self.payslip.move_id.line_ids
            ),
            sorted(
                (line.account_id.code, line.credit, line.debit)
                for line in refund.move_id.line_ids
            ),
        )

    def test_refund_seen_in_payslip_company(self):
        """Who can see the refund: a manager of the payslip's company, and not
        a manager of the other company only."""
        refund = self._refund_in_other_company()
        domain = [("id", "=", refund.id)]

        def search_as(user):
            return (
                self.env["hr.payslip"]
                .with_user(user)
                .with_context(allowed_company_ids=user.company_ids.ids)
                .search(domain)
            )

        self.assertEqual(search_as(self.manager_here), refund)
        self.assertFalse(search_as(self.manager_there))

    def test_refunds_of_several_companies(self):
        """Payslips of two companies refunded together: each refund belongs
        to its own payslip's company and takes its numbering."""
        bruno = self.env["hr.employee"].create(
            {"name": "Bruno Inventado Gómez", "company_id": self.other.id}
        )
        bruno.version_id.write(
            {
                "date_version": date(2026, 1, 1),
                "contract_date_start": date(2026, 1, 1),
                "wage": 30000.0,
            }
        )
        values = {
            "employee_id": bruno.id,
            "company_id": self.other.id,
            "contract_id": bruno.version_id.id,
            "date_from": date(2026, 3, 1),
            "date_to": date(2026, 3, 31),
        }
        if self.has_accounting:
            values["journal_id"] = self.other_journal.id
        other_payslip = self.env["hr.payslip"].with_company(self.other).create(values)
        other_payslip.with_company(self.other).compute_sheet()
        other_payslip.with_company(self.other).action_payslip_done()
        both = self.payslip | other_payslip
        action = (
            both.with_user(self.manager)
            .with_context(allowed_company_ids=[self.company.id, self.other.id])
            .refund_sheet()
        )
        self.assertEqual(self.payslip.refunded_id.company_id, self.company)
        self.assertEqual(other_payslip.refunded_id.company_id, self.other)
        self.assertTrue(self.payslip.refunded_id.number.startswith("NOMA/"))
        self.assertTrue(other_payslip.refunded_id.number.startswith("NOMB/"))
        self.assertEqual(
            self.env["hr.payslip"].search(action["domain"]), both.refunded_id
        )

    def test_refunds_made_before_are_reported_not_changed(self):
        """A refund made in the other company before this correction (made
        here with the correction switched off) is listed in the server log at
        install and update, and left as it is."""
        refund = self._refund_in_other_company(**{OFF: True})
        self.assertEqual(refund.company_id, self.other, "payroll's own behaviour")
        number = refund.number
        with self.assertLogs(
            "odoo.addons.payroll_worked_days_fix.hooks", logging.WARNING
        ) as logs:
            found = report_foreign_refunds(self.env)
        self.assertEqual(found, refund)
        self.assertIn(number, logs.output[0])
        self.assertIn(self.payslip.number, logs.output[0])
        self.assertEqual(refund.company_id, self.other, "not changed")
        self.assertEqual(refund.number, number, "not changed")

    def test_no_report_when_every_refund_is_right(self):
        """Nothing to report: no warning."""
        self._refund_in_other_company()
        with self.assertNoLogs(
            "odoo.addons.payroll_worked_days_fix.hooks", logging.WARNING
        ):
            self.assertFalse(report_foreign_refunds(self.env))
