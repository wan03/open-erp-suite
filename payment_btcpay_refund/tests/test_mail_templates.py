# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Every mail template renders on a record whose optional fields are empty:
Odoo renders templates on the first existing record when a module is installed
or updated (issue #242)."""

from freezegun import freeze_time

from odoo.tests import tagged

from odoo.addons.payment_btcpay_coins.tests.common import NOW, BTCPayCoinsCommon

_RENDERED = ("subject", "body_html", "email_from", "email_to", "partner_to", "lang")


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestMailTemplates(BTCPayCoinsCommon):
    def _templates(self):
        data = self.env["ir.model.data"].search(
            [("module", "=", "payment_btcpay_refund"), ("model", "=", "mail.template")]
        )
        return self.env["mail.template"].browse(data.mapped("res_id"))

    def _render_all(self, template, record):
        for field in _RENDERED:
            if template[field]:
                rendered = template._render_field(field, record.ids)
                self.assertIn(record.id, rendered, field)

    def test_templates_render_on_empty_records(self):
        """R80, R86, R88, R90: the five templates render on a refund
        transaction, a review and a task without partner email, address,
        link, amounts or documents, and on the first record of their model."""
        partner = self.env["res.partner"].create({"name": "Sin datos"})
        tx = (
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
        review = (
            self.env["payment.btcpay.review"]
            .sudo()
            .create({"transaction_id": tx.id, "kind": "unconfirmed"})
        )
        task = (
            self.env["payment.btcpay.refund.task"]
            .sudo()
            .create(
                {
                    "company_id": self.c1.id,
                    "payment_method_id": self.coin_btc.id,
                    "source_transaction_id": tx.id,
                    "currency_id": self.dop.id,
                }
            )
        )
        records = {
            "payment.transaction": tx,
            "payment.btcpay.review": review,
            "payment.btcpay.refund.task": task,
        }
        templates = self._templates()
        self.assertEqual(len(templates), 5)
        for template in templates:
            self._render_all(template, records[template.model])
            first = self.env[template.model].search([], limit=1)
            self._render_all(template, first)

    def test_templates_in_spanish(self):
        """R80, R86, R88, R90: the subjects read in Spanish."""
        self.env["ir.module.module"]._load_module_terms(
            ["payment_btcpay_refund"], ["es_DO"], overwrite=True
        )
        subjects = {
            "mail_template_refund_claim": "Reclame su reembolso",
            "mail_template_review_refund_claim": "Reclame su reembolso",
            "mail_template_refund_address_request": (
                "Indíquenos dónde devolverle su dinero"
            ),
            "mail_template_refund_address_reminder": (
                "Recordatorio: indíquenos dónde devolverle su dinero"
            ),
            "mail_template_refund_sent": "Le enviamos su reembolso",
        }
        for xmlid, subject in subjects.items():
            template = self.env.ref(f"payment_btcpay_refund.{xmlid}")
            self.assertTrue(
                template.with_context(lang="es_DO").subject.startswith(subject), xmlid
            )
