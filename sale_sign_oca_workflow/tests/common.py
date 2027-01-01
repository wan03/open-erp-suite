# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Common data of the quotation tests (specs/sign_oca_workflow.md, "Common data"
and test 63): the signing workflow's C, U1-U4 and P1-P5, a service product and
the quotation SO1. Everything is fictional."""

import base64
import io
import json
from datetime import date

from PIL import Image

from odoo import Command

from odoo.addons.sign_oca_workflow.tests.common import LANG
from odoo.addons.sign_oca_workflow.tests.test_completion import CompletionCommon


class SaleSignCommon(CompletionCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["sale", "sale_sign_oca_workflow"], [LANG], overwrite=True
        )
        # U3 «Marta Ventas»: sign «User: Own Documents Only» and sales user.
        groups = cls.env.ref("sales_team.group_sale_salesman")
        if "mrp.bom" in cls.env:
            # Confirming an order may read bills of materials when manufacturing
            # is installed too.
            groups |= cls.env.ref("mrp.group_mrp_user")
        cls.u3.write({"group_ids": [Command.link(group.id) for group in groups]})
        cls.u1.write(
            {
                "group_ids": [
                    Command.link(cls.env.ref("sales_team.group_sale_salesman").id)
                ]
            }
        )
        cls.service = cls.env["product.product"].create(
            {
                "name": "Servicio de prueba",
                "type": "service",
                "list_price": 10000.0,
                "taxes_id": [Command.clear()],
            }
        )
        cls.company.write(
            {"portal_confirmation_sign": True, "portal_confirmation_pay": False}
        )
        # The quotation's report is printed for real (R117): its page fetches its
        # styles from this test server, not from the fictional web.base.url.
        cls.env["ir.config_parameter"].sudo().set_param("report.url", cls.base_url())

    # Records -----------------------------------------------------------------
    def make_so1(self, **values):
        """SO1 for P1: one line «Servicio de prueba» 1 x 10,000.00, valid until
        2027-03-31, salesperson U3."""
        vals = {
            "partner_id": self.p1.id,
            "user_id": self.u3.id,
            "validity_date": date(2027, 3, 31),
            "order_line": [
                Command.create(
                    {
                        "product_id": self.service.id,
                        "name": "Servicio de prueba",
                        "product_uom_qty": 1,
                        "price_unit": 10000.0,
                        "tax_ids": [Command.clear()],
                    }
                )
            ],
        }
        vals.update(values)
        return self.env["sale.order"].with_user(self.u3).create(vals).sudo()

    def wizard_for(self, order, user=None):
        """«Enviar a firmar» opened on the order (R116)."""
        user = user or self.u3
        action = order.with_user(user).action_sign_workflow_send()
        return (
            self.env[action["res_model"]]
            .with_user(user)
            .with_context(**action["context"])
            .create({})
        )

    def send_order(self, order, user=None, **values):
        """Open the wizard, change `values`, send; the invitations are delivered
        at once. Returns the request."""
        wizard = self.wizard_for(order, user=user)
        if values:
            wizard.write(values)
        with self.mock_mail_gateway():
            action = wizard.action_send()
            self.env["mail.mail"].sudo().process_email_queue()
            self.sent_mails = list(self._mails)
        return self.env["sign.oca.request"].browse(action["res_id"]).sudo()

    def sign_request(self, request):
        """Every active signer signs by method; completion e-mails are kept."""
        with self.mock_mail_gateway():
            self.sign_all(request)
            self.env["mail.mail"].sudo().process_email_queue()
            self.completion_mails = list(self._mails)
        return request

    def source_data(self, request):
        return json.loads(self.events(request, "source_updated").data)

    def signed_notes(self, order):
        return order.message_ids.filtered(
            lambda m: "Presupuesto firmado electrónicamente" in (m.body or "")
        )

    def image_size(self, value):
        return Image.open(io.BytesIO(base64.b64decode(value))).size
