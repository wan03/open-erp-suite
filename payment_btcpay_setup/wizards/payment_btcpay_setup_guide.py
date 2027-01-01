# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, fields, models


class PaymentBtcpaySetupGuide(models.TransientModel):
    """The setup guide of crypto payments (R98, spec section 10.2), shown in
    the back end to Settings administrators."""

    _name = "payment.btcpay.setup.guide"
    _description = "Crypto payments setup guide"

    content = fields.Html(compute="_compute_content", sanitize=False)

    @api.depends_context("lang")
    def _compute_content(self):
        html = self.env["ir.qweb"]._render("payment_btcpay_setup.setup_guide", {})
        for guide in self:
            guide.content = html
