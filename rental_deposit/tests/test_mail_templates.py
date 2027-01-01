# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #242: every mail template of the module renders on a deposit whose
optional fields are empty.

Community renders a template on the first record of its model when the
template is created or written (``mail.template._check_can_be_rendered``),
that is when the module is installed or updated on a database in use."""

from odoo.tests import tagged

from .common import RentalDepositCommon

TEMPLATES = (
    "rental_deposit.mail_template_rental_deposit_request",
    "rental_deposit.mail_template_rental_deposit_receipt",
    "rental_deposit.mail_template_rental_deposit_settlement",
)


@tagged("post_install", "-at_install")
class TestMailTemplates(RentalDepositCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.templates = cls.env["mail.template"].browse(
            [cls.env.ref(xmlid).id for xmlid in TEMPLATES]
        )
        # A bare customer (no email, no language, no address) and a deposit
        # that was never requested, paid or settled.
        cls.bare_partner = cls.env["res.partner"].create(
            {"name": "Cliente Sin Datos", "lang": False}
        )

    def _bare_deposit(self):
        order = self._quotation(partner=self.bare_partner)
        order.user_id = False
        return self.env["rental.deposit"].sudo().create({"order_id": order.id})

    def _render_all(self, deposit):
        results = {}
        for template in self.templates:
            for fname in sorted(template._get_dynamic_field_names()):
                results[(template.name, fname)] = template._render_field(
                    fname, deposit.ids, compute_lang=True
                )[deposit.id]
        return results

    def test_render_bare_deposit(self):
        """Issue #242: the three templates render on a draft deposit with
        every optional field empty."""
        deposit = self._bare_deposit()
        self.assertEqual(deposit.state, "draft")
        self.assertFalse(deposit.payment_url)
        self.assertFalse(deposit.payment_ids)
        for (template_name, fname), rendered in self._render_all(deposit).items():
            self.assertNotIn("False", str(rendered), (template_name, fname))

    def test_render_settled_deposit(self):
        """The templates render the amounts of a deposit in use."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        self._register(deposit)
        results = self._render_all(deposit)
        receipt = results[("Security deposit receipt", "body_html")]
        self.assertIn(deposit.name, str(receipt))
        self.assertIn("This receipt is not a fiscal document.", str(receipt))
        for (template_name, fname), rendered in results.items():
            self.assertNotIn("False", str(rendered), (template_name, fname))

    def test_install_check(self):
        """Issue #242: the check Community runs when the data file is loaded
        passes with deposits in the database, the bare one first."""
        self._bare_deposit()
        self._so_a()
        for deposit in self.env["rental.deposit"].search([]):
            for template in self.templates:
                for fname in template._get_dynamic_field_names():
                    template._render_field(fname, deposit.ids)
        self.templates._check_can_be_rendered()
        for template in self.templates:
            template.write({"body_html": template.body_html})
