# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #242: the R38 email templates render on any journal entry.

When a mail template is created or written, Community renders it on the first
record of its model (``mail.template._check_can_be_rendered``). On a database
that already has invoices, that record is an ordinary invoice: no contract, no
charge attempt, no payment method, maybe no number. Installing the module
failed there. All names are made up.
"""

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

TEMPLATES = (
    "contract_payment_token.mail_template_charge_retry",
    "contract_payment_token.mail_template_charge_pay",
    "contract_payment_token.mail_template_charge_add_method",
)


@tagged("post_install", "-at_install")
class TestChargeTemplatesWithoutContract(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # No email, no language, no address: every optional field is empty.
        cls.customer = cls.env["res.partner"].create({"name": "Cliente Inventado"})
        cls.templates = cls.env["mail.template"].browse(
            [cls.env.ref(xmlid).id for xmlid in TEMPLATES]
        )
        # A draft invoice dated after every other entry, so that it is the
        # record Community picks to check a template (account.move is ordered
        # by date, newest first). A draft has no number yet.
        cls.draft = cls.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": cls.customer.id,
                "invoice_date": "2099-12-31",
                "date": "2099-12-31",
                "invoice_line_ids": [
                    Command.create({"name": "Servicio inventado", "price_unit": 100.0})
                ],
            }
        )
        cls.posted = cls.init_invoice(
            "out_invoice", partner=cls.customer, amounts=[100.0], post=True
        )
        cls.refund = cls.init_invoice(
            "out_refund", partner=cls.customer, amounts=[40.0], post=True
        )
        cls.bill = cls.init_invoice(
            "in_invoice", partner=cls.customer, amounts=[70.0], post=True
        )
        cls.entry = cls.env["account.move"].create(
            {"move_type": "entry", "date": fields.Date.today()}
        )

    def _render_all(self, move):
        """Render every dynamic field of every template on `move`."""
        results = {}
        for template in self.templates:
            for fname in sorted(template._get_dynamic_field_names()):
                results[(template.name, fname)] = template._render_field(
                    fname, move.ids, compute_lang=True
                )[move.id]
        return results

    def test_draft_invoice_without_contract(self):
        """Issue #242, R38: the three templates render on a draft customer
        invoice with no number, no contract, no charge attempt, no payment
        method and a customer with no email or language."""
        self.assertFalse(self.draft.name)
        self.assertFalse(self.draft.contract_charge_contract_id)
        self.assertFalse(self.draft.contract_charge_last_attempt_id)
        results = self._render_all(self.draft)
        for (template_name, fname), rendered in results.items():
            self.assertNotIn("False", str(rendered), (template_name, fname))
        for template in self.templates:
            body = str(results[(template.name, "body_html")])
            # No contract: no link to a contract page.
            self.assertNotIn("/my/contracts", body, template.name)
            self.assertFalse(results[(template.name, "partner_to")], template.name)

    def test_other_entries_without_contract(self):
        """Issue #242, R38: the templates also render on a posted invoice, a
        credit note, a vendor bill and a miscellaneous entry with no line."""
        for move in self.posted | self.refund | self.bill | self.entry:
            with self.subTest(move_type=move.move_type):
                results = self._render_all(move)
                for (template_name, fname), rendered in results.items():
                    self.assertNotIn("False", str(rendered), (template_name, fname))

    def test_install_check(self):
        """Issue #242: the check Community runs when the templates are loaded
        (on install and on update) passes on a database with invoices."""
        self.assertEqual(self.env["account.move"].search([], limit=1), self.draft)
        self.templates._check_can_be_rendered()
        for template in self.templates:
            # What loading the data file does on module update.
            template.write({"body_html": template.body_html})
