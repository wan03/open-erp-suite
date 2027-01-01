# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class SignOcaRequest(models.Model):
    _inherit = "sign.oca.request"

    def _sign_workflow_sale_order(self):
        record = self.sudo().record_ref
        if record and record._name == "sale.order":
            return record
        return None

    def _sign_workflow_before_send(self):
        """R116, R122: a quotation is sent only while it is one, and once at a
        time, whatever the path (wizard, template, code)."""
        result = super()._sign_workflow_before_send()
        order = self._sign_workflow_sale_order()
        if order:
            order._sign_workflow_check_can_send()
        return result

    def action_send(self, sign_now=False, message=""):
        """R125: sending a draft quotation to sign marks it sent."""
        self.ensure_one()
        was_draft = self.state == "1_draft"
        result = super().action_send(sign_now=sign_now, message=message)
        order = self._sign_workflow_sale_order()
        if (
            was_draft
            and order
            and self.workflow_enabled
            and self.state == "0_sent"
            and order.state == "draft"
        ):
            order.action_quotation_sent()
        return result
