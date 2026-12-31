# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Every mail template renders on a record whose optional fields are empty:
Odoo renders templates on the first existing record when a module is installed
or updated (issue #254, #242)."""

from freezegun import freeze_time

from odoo.tests import tagged

from .common import NOW, BTCPayCoinsCommon

_RENDERED = ("subject", "body_html", "email_from", "email_to", "partner_to", "lang")


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestMailTemplates(BTCPayCoinsCommon):
    def _bare_transaction(self):
        partner = self.env["res.partner"].create({"name": "Sin datos"})
        return (
            self.env["payment.transaction"]
            .with_context(btcpay_skip_offer_check=True)
            .create(
                {
                    "provider_id": self.b1.id,
                    "payment_method_id": self.coin_btc.id,
                    "partner_id": partner.id,
                    "amount": 0.0,
                    "currency_id": self.dop.id,
                    "reference": "VACIA-1",
                }
            )
        )

    def _render_all(self, template, record):
        for field in _RENDERED:
            if template[field]:
                rendered = template._render_field(field, record.ids)
                self.assertIn(record.id, rendered, field)

    def test_templates_render_on_empty_records(self):
        """R43, R57: «Pago confirmado» and «Estamos revisando su pago» render
        on a transaction without documents, email, coin facts or place, and on
        a review without amounts, coin or note."""
        tx = self._bare_transaction()
        review = (
            self.env["payment.btcpay.review"]
            .sudo()
            .create({"transaction_id": tx.id, "kind": "unconfirmed"})
        )
        templates = (
            self.env["mail.template"]
            .search(
                [
                    (
                        "model_id.model",
                        "in",
                        ("payment.transaction", "payment.btcpay.review"),
                    )
                ]
            )
            .filtered(
                lambda t: t.get_external_id()[t.id].startswith("payment_btcpay_coins.")
            )
        )
        self.assertEqual(len(templates), 2)
        for template in templates:
            record = tx if template.model == "payment.transaction" else review
            self._render_all(template, record)
        # The same on the first record of each model, as an update does.
        for template in templates:
            first = self.env[template.model].search([], limit=1)
            self._render_all(template, first)

    def test_templates_in_spanish(self):
        """R43, R57: the templates speak Spanish to Spanish-speaking customers."""
        confirmed = self.env.ref("payment_btcpay_coins.mail_template_payment_confirmed")
        reviewing = self.env.ref("payment_btcpay_coins.mail_template_review_customer")
        self.assertEqual(
            confirmed.with_context(lang="es_DO").subject.split(":")[0],
            "Pago confirmado",
        )
        self.assertIn(
            "Estamos revisando su pago", reviewing.with_context(lang="es_DO").subject
        )
