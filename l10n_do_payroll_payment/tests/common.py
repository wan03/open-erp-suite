# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/payroll_payment_batch.md, "Fixtures for
l10n_do_payroll_payment (tests 21-28)": l10n_do_payroll's shared fixtures
(company "Prueba Nómina SRL", Ana and Darío), the bank journal "Banesco Nómina"
and the salary accounts. Every company, person, account and identity number
here is fictional."""

import calendar

from freezegun import freeze_time

from odoo import Command
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools.misc import file_open

from odoo.addons.l10n_do_payroll.tests.common import D, DoPayrollData

MODULE = "l10n_do_payroll_payment"
LANG = "es_DO"
FILES_DIR = f"{MODULE}/tests/files"
# The modules whose texts users of this module read.
TEXT_MODULES = [
    MODULE,
    "payroll_payment_batch",
    "l10n_do_payroll",
    "l10n_do_bank_payment_file",
]
APPROVER_GROUP = "payroll_payment_batch.group_payroll_payment_approver"
DP1_NOTE = "Convenio colectivo 2025-2027, cláusula 12 (ficticio)"


class DoPaymentData(DoPayrollData):
    @classmethod
    def _setup_payment(cls):
        """The whole fixture: company, people, users, bank, DP1 answered with
        ``convenio_colectivo`` from 2026-01-01."""
        cls._setup_company()
        cls._users()
        cls._setup_people()
        cls._spanish_texts()
        cls.env = cls.env(context=dict(cls.env.context, lang=LANG))
        cls.company.partner_id.lang = LANG
        cls._payment_users()
        cls._setup_bank()
        cls.dp1 = cls._answer_dp1("convenio_colectivo", D(2026, 1, 1), note=DP1_NOTE)

    @classmethod
    def _spanish_texts(cls):
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms(
            TEXT_MODULES, [LANG], overwrite=True
        )

    @classmethod
    def _payment_users(cls):
        common = {
            "company_id": cls.company.id,
            "company_ids": [Command.set(cls.company.ids)],
            "lang": LANG,
            "tz": "America/Santo_Domingo",
        }
        for user in (cls.manager, cls.officer, cls.hr_user, cls.accountant):
            user.write({"lang": LANG, "tz": "America/Santo_Domingo"})
        # The payroll manager trusts salary accounts (Community's group).
        cls.manager.group_ids = [
            Command.link(cls.env.ref("account.group_validate_bank_account").id),
            Command.link(cls.env.ref("base.group_partner_manager").id),
        ]
        cls.approver = new_test_user(
            cls.env,
            login="aprobadora",
            name="Aprobadora",
            groups=f"base.group_user,{APPROVER_GROUP}",
            **common,
        )
        cls.treasurer = new_test_user(
            cls.env,
            login="tesorera",
            name="Tesorera",
            groups="base.group_user,account_payment_batch_oca.group_account_payment",
            **common,
        )

    @classmethod
    def _setup_bank(cls):
        """Bank journal "Banesco Nómina" with the company's account 1234567890
        at Banesco, a Banesco method line of type PP by ACH, and the salary
        accounts of Ana (Banesco, savings) and Darío (Popular, savings)."""
        cls.bank_banesco = cls.env.ref("l10n_do_bank_payment_file.bank_banesco")
        cls.bank_popular = cls.env.ref("l10n_do_bank_payment_file.bank_popular")
        cls.dop = cls.company.currency_id
        cls.company_account = cls.env["res.partner.bank"].create(
            {
                "acc_number": "1234567890",
                "partner_id": cls.company.partner_id.id,
                "bank_id": cls.bank_banesco.id,
                "currency_id": cls.dop.id,
            }
        )
        cls.bank_journal = cls.env["account.journal"].create(
            {
                "name": "Banesco Nómina",
                "code": "BNOM",
                "type": "bank",
                "company_id": cls.company.id,
                "bank_account_id": cls.company_account.id,
            }
        )
        cls.account_transit = cls.env["account.account"].create(
            {
                "name": "Pagos de nómina en tránsito",
                "code": "11019999",
                "account_type": "asset_current",
                "reconcile": True,
                "company_ids": [Command.set(cls.company.ids)],
            }
        )
        cls.method_line = cls.env["account.payment.method.line"].create(
            {
                "name": "Banesco nómina",
                "journal_id": cls.bank_journal.id,
                "payment_method_id": cls.env.ref(
                    "l10n_do_bank_payment_file.payment_method_banesco"
                ).id,
                "payment_account_id": cls.account_transit.id,
                "payment_order_ok": True,
                "selectable": True,
                "group_lines": True,
                "l10n_do_transaction_type": "PP",
                "l10n_do_channel": "ach",
            }
        )
        cls.ana_account = cls._salary_account(
            cls.ana, "001234500011", cls.bank_banesco
        )
        cls.dario_account = cls._salary_account(
            cls.dario, "0712300044", cls.bank_popular
        )

    @classmethod
    def _salary_account(cls, employee, number, bank, account_type="savings"):
        account = cls.env["res.partner.bank"].create(
            {
                "acc_number": number,
                "partner_id": employee.work_contact_id.id,
                "bank_id": bank.id,
                "l10n_do_account_type": account_type,
                "allow_out_payment": True,
            }
        )
        employee.bank_account_ids = [Command.set(account.ids)]
        return account

    @classmethod
    def _answer_dp1(cls, option, start, **extra):
        decision = cls.env["l10n_do.payroll.decision"].search([("code", "=", "DP1")])
        values = {
            "decision_id": decision.id,
            "option_id": decision.option_ids.filtered(lambda o: o.code == option).id,
            "date_from": start,
            "adviser_name": "Abogada laboral (ficticia)",
            "adviser_role": "Asesora externa",
            "company_id": cls.company.id,
        }
        values.update(extra)
        return cls.env["l10n_do.payroll.decision.answer"].create(values)

    @classmethod
    def _monthly(cls, employee, year=2026, month=3, inputs=None):
        """A computed monthly payslip, as l10n_do_payroll's ``payslip`` makes
        it, usable in ``setUpClass``."""
        start = D(year, month, 1)
        end = D(year, month, calendar.monthrange(year, month)[1])
        Payslip = cls.env["hr.payslip"]
        values = Payslip.get_payslip_vals(start, end, employee.id)["value"]
        slip = Payslip.create(
            {
                "employee_id": employee.id,
                "company_id": cls.company.id,
                "date_from": start,
                "date_to": end,
                "contract_id": values["contract_id"],
                "struct_id": values["struct_id"],
                "journal_id": cls.journal.id,
                "worked_days_line_ids": [
                    Command.create(line) for line in values["worked_days_line_ids"]
                ],
                "input_line_ids": [
                    Command.create(line) for line in values["input_line_ids"]
                ],
            }
        )
        for code, amount in (inputs or {}).items():
            line = slip.input_line_ids.filtered(lambda x, code=code: x.code == code)
            line.amount = amount
        slip.compute_sheet()
        return slip

    @classmethod
    def _confirmed(cls, employee, year=2026, month=3, inputs=None):
        """A confirmed monthly payslip; the administrator of the test confirms
        it, as l10n_do_payroll's tests do."""
        slip = cls._monthly(employee, year, month, inputs)
        slip.action_payslip_done()
        return slip

    # Paying (R11, R29, R39)

    def pay(self, slips, user=None, date=None, description="Nómina marzo 2026"):
        """Pagar por banco on a selection of payslips."""
        wizard = (
            self.env["payroll.pay.bank"]
            .with_user(user or self.manager)
            .with_context(active_model="hr.payslip", active_ids=slips.ids)
            .create(
                {
                    "payment_method_line_id": self.method_line.id,
                    "date": date or D(2026, 3, 31),
                    "description": description,
                }
            )
        )
        return wizard._payroll_pay()

    def confirm(self, order):
        order.with_user(self.manager).draft2open()

    def approve(self, order):
        order.with_user(self.approver)._payroll_approve(reviewed=True)

    def generate(self, order):
        """Confirmed by the payroll manager, approved by Aprobadora and
        generated by the payroll manager; returns the file's bytes."""
        if order.state == "draft":
            self.confirm(order)
        if order.payroll_approval_state != "approved":
            self.approve(order)
        order.with_user(self.manager).open2generated()
        self.assertEqual(order.state, "generated")
        return order.sudo().payment_file_id.raw

    def upload(self, order):
        order.with_user(self.treasurer).generated2uploaded()
        self.assertEqual(order.state, "uploaded")

    def skipped(self, result):
        return {slip.employee_id.name: code for slip, code, _text in result["skipped"]}

    def skipped_text(self, result):
        return "\n".join(text for _slip, _code, text in result["skipped"])

    def lines_table(self, order):
        return [
            (
                line.partner_id.name,
                line.partner_bank_id.acc_number,
                line.amount_currency,
            )
            for line in order.sudo().payment_line_ids.sorted("id")
        ]

    def expected(self, name):
        with file_open(f"{FILES_DIR}/{name}", "rb") as f:
            return f.read()

    def records(self, content):
        """The file's records, without their CR LF."""
        self.assertTrue(content.endswith(b"\r\n"))
        return content.decode("ascii").split("\r\n")[:-1]


class DoPaymentCase(DoPaymentData, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.startClassPatcher(freeze_time("2026-03-30"))
        cls._setup_payment()
