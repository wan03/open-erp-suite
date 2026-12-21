# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from freezegun import freeze_time

from odoo import Command
from odoo.tools.misc import file_open

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

FILES_DIR = "l10n_do_bank_payment_file/tests/files"
MODULE = "l10n_do_bank_payment_file"


class BanescoCommon(AccountTestInvoicingCommon):
    """Common setup of the spec's acceptance tests 5-16 (specs/
    l10n_do_bank_payment_file.md). Every company, person, RNC, account and
    number is fictional (R53)."""

    # "Today" of the acceptance tests; None runs on the real clock.
    freeze_date = "2026-12-10"

    @classmethod
    @AccountTestInvoicingCommon.setup_country("do")
    @AccountTestInvoicingCommon.setup_chart_template("generic_coa")
    def setUpClass(cls):
        super().setUpClass()
        if cls.freeze_date:
            cls.startClassPatcher(freeze_time(cls.freeze_date))
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.env.user.group_ids = [
            Command.link(
                cls.env.ref("account_payment_batch_oca.group_account_payment").id
            )
        ]
        cls.company = cls.company_data["company"]
        cls.company.with_context(no_vat_validation=True).write(
            {"name": "Comercial Prueba Caribe SRL", "vat": "199000005"}
        )
        cls.dop = cls.company.currency_id
        cls.usd = cls.setup_other_currency("USD")
        cls.bank_banesco = cls.env.ref(f"{MODULE}.bank_banesco")
        cls.bank_popular = cls.env.ref(f"{MODULE}.bank_popular")
        cls.bank_banreservas = cls.env.ref(f"{MODULE}.bank_banreservas")
        cls.bank_bhd = cls.env.ref(f"{MODULE}.bank_bhd")
        cls.banesco_method = cls.env.ref(f"{MODULE}.payment_method_banesco")
        # Journal "Banesco DOP" with the company's account 1234567890 at Banesco.
        cls.company_account = cls.env["res.partner.bank"].create(
            {
                "acc_number": "1234567890",
                "partner_id": cls.company.partner_id.id,
                "bank_id": cls.bank_banesco.id,
                "currency_id": cls.dop.id,
            }
        )
        cls.journal = cls.company_data["default_journal_bank"]
        cls.journal.write(
            {"name": "Banesco DOP", "bank_account_id": cls.company_account.id}
        )
        cls.method_line = cls._banesco_method_line(cls.journal)
        # A method with OCA's file-less behaviour, to compare with (R4, R47).
        cls.manual_method = (
            cls.env["account.payment.method"]
            .sudo()
            .create(
                {
                    "name": "Test manual transfer",
                    "code": "test_manual",
                    "payment_type": "outbound",
                    "payment_order_ok": True,
                    "bank_account_required": True,
                }
            )
        )
        cls.manual_line = cls.env["account.payment.method.line"].create(
            {
                "name": "Manual transfers",
                "journal_id": cls.journal.id,
                "payment_method_id": cls.manual_method.id,
                "selectable": True,
            }
        )
        Partner = cls.env["res.partner"].with_context(no_vat_validation=True)
        cls.s1 = Partner.create(
            {
                "name": "Suplidora Ñame & Hijos, S.R.L.",
                "is_company": True,
                "vat": "1-99-00008-2",
                "email": "pagos@suplidora.example",
                "phone": "+1 809-555-0101",
            }
        )
        cls.s2 = Partner.create(
            {"name": "José Pérez Núñez", "is_company": False, "vat": "001-0000000-9"}
        )
        cls.s3 = Partner.create(
            {
                "name": "Ferretería La Tuerca, E.I.R.L.",
                "is_company": True,
                "vat": "199000031",
            }
        )
        cls.s4 = Partner.create(
            {
                "name": "Servicios Técnicos del Este, S.A.",
                "is_company": True,
                "vat": "199000021",
                "email": "cobros@ste",
                "phone": "809-555-0102",
            }
        )
        cls.s1_account = cls._account(
            cls.s1, "001234567890", cls.bank_banesco, "current"
        )
        cls.s2_account = cls._account(cls.s2, "0712345678", cls.bank_popular, "savings")
        cls.s3_account = cls._account(
            cls.s3, "960-012345-6", cls.bank_banreservas, "current"
        )
        cls.s4_account = cls._account(cls.s4, "23456789012", cls.bank_bhd, "current")
        cls.b1 = cls._bill(cls.s1, 15000.00, "FACT-1001", "2026-12-12")
        cls.b2 = cls._bill(cls.s1, 2500.50, "FACT-1002", "2026-12-14")
        cls.b3 = cls._bill(cls.s2, 8250.75, "Honorarios nov/2026", "2026-12-15")
        cls.b4 = cls._bill(cls.s3, 1000.00, "B0100000045", "2026-12-15")
        cls.b5 = cls._bill(cls.s4, 49999.99, "Contrato 7/2026", "2026-12-11")
        cls.b6 = cls._bill(cls.s1, 300.00, "FACT-1003", "2026-12-11")

    @classmethod
    def _banesco_method_line(cls, journal, **vals):
        return cls.env["account.payment.method.line"].create(
            {
                "name": "Banesco file",
                "journal_id": journal.id,
                "payment_method_id": cls.banesco_method.id,
                "selectable": True,
                "group_lines": True,
                "l10n_do_transaction_type": "PP",
                "l10n_do_channel": "ach",
                **vals,
            }
        )

    @classmethod
    def _account(cls, partner, number, bank, acc_type, **vals):
        return cls.env["res.partner.bank"].create(
            {
                "acc_number": number,
                "partner_id": partner.id,
                "bank_id": bank.id,
                "l10n_do_account_type": acc_type,
                "allow_out_payment": True,
                **vals,
            }
        )

    @classmethod
    def _bill(cls, partner, amount, reference, due, currency=None, account=None):
        if account is None:
            account = partner.bank_ids[:1]
        bill = cls.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": partner.id,
                "invoice_date": "2026-12-01",
                "invoice_date_due": due,
                "payment_reference": reference,
                "currency_id": (currency or cls.dop).id,
                "partner_bank_id": account.id,
                "preferred_payment_method_line_id": cls.method_line.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Supplies",
                            "quantity": 1.0,
                            "price_unit": amount,
                            "account_id": cls.company_data[
                                "default_account_expense"
                            ].id,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
            }
        )
        bill.action_post()
        return bill

    def _order(
        self,
        bills,
        method_line=None,
        date_prefered="fixed",
        date_scheduled="2026-12-15",
        **vals,
    ):
        """A payment order with one payment line per bill, in the bills' order."""
        order = self.env["account.payment.order"].create(
            {
                "payment_type": "outbound",
                "payment_method_line_id": (method_line or self.method_line).id,
                **vals,
            }
        )
        # OCA computes the date type from the method line at creation.
        order.write(
            {
                "date_prefered": date_prefered,
                "date_scheduled": date_scheduled if date_prefered == "fixed" else False,
            }
        )
        for bill in bills:
            bill.line_ids.filtered(
                lambda line: line.account_id.account_type == "liability_payable"
            ).create_payment_line_from_move_line(order)
        return order

    def _generate(self, order):
        order.draft2open()
        order.open2generated()
        self.assertEqual(order.state, "generated")
        return order.payment_file_id.raw

    def _expected(self, name):
        with file_open(f"{FILES_DIR}/{name}", "rb") as f:
            return f.read()

    def _records(self, content):
        """The file's records, without their CR LF."""
        self.assertTrue(content.endswith(b"\r\n"))
        return content.decode("ascii").split("\r\n")[:-1]
