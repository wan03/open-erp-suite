# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import fields, models


class SignOcaWorkflowSourceMixin(models.AbstractModel):
    """R115: a model whose records can be sent to sign (quotations, contracts).

    Models that use it override the hooks; the glue modules (I6, I7) add the
    buttons to their forms.
    """

    _name = "sign.oca.workflow.source.mixin"
    _description = "Record that can be sent to sign"

    sign_workflow_request_ids = fields.Many2many(
        "sign.oca.request",
        string="Signature requests",
        compute="_compute_sign_workflow_requests",
    )
    sign_workflow_request_count = fields.Integer(
        string="Signatures", compute="_compute_sign_workflow_requests"
    )
    sign_workflow_can_send = fields.Boolean(compute="_compute_sign_workflow_requests")

    def _compute_sign_workflow_requests(self):
        Request = self.env["sign.oca.request"]
        for record in self:
            if not record.id:
                record.sign_workflow_request_ids = Request
                record.sign_workflow_request_count = 0
                record.sign_workflow_can_send = False
                continue
            refs = f"{record._name},{record.id}"
            requests = Request.sudo().search([("record_ref", "=", refs)])
            record.sign_workflow_request_ids = requests
            record.sign_workflow_request_count = len(requests)
            record.sign_workflow_can_send = "0_sent" not in requests.mapped("state")

    # Hooks ----------------------------------------------------------------------------
    def _sign_workflow_report(self):
        """The report (ir.actions.report) printed as the document (R117)."""
        return self.env["ir.actions.report"]

    def _sign_workflow_default_signers(self):
        """Lines of the wizard: dicts with role, partner, step and otp_channel."""
        return []

    def _sign_workflow_watched_fields(self):
        """Fields whose change cancels a sent request (R119)."""
        return []

    def _sign_workflow_on_completed(self, request):
        """R121: what the record does once the request is complete; returns the
        data of the `source_updated` event."""
        return {}

    def _sign_workflow_document_name(self):
        self.ensure_one()
        return self.display_name

    def _sign_workflow_document_reference(self):
        self.ensure_one()
        return self.display_name

    def _sign_workflow_document_date(self):
        self.ensure_one()
        return fields.Date.context_today(self)

    def _sign_workflow_default_expiry(self):
        """R20, R116: the expiry date proposed when sending; the company's default
        validity unless the model says otherwise."""
        self.ensure_one()
        company = self._sign_workflow_company()
        days = company.sign_workflow_validity_days
        return (
            company._sign_workflow_today() + timedelta(days=days) if days > 0 else False
        )

    def _sign_workflow_company(self):
        self.ensure_one()
        return self["company_id"] if "company_id" in self._fields else self.env.company

    # Actions --------------------------------------------------------------------------
    def action_sign_workflow_send(self):
        """R116: open «Enviar a firmar»."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send to sign"),
            "res_model": "sign.oca.workflow.send",
            "view_mode": "form",
            "target": "new",
            "context": {"active_model": self._name, "active_id": self.id},
        }

    def action_sign_workflow_requests(self):
        """R115: the smart button «Firmas»."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Signatures"),
            "res_model": "sign.oca.request",
            "view_mode": "list,form",
            "domain": [("id", "in", self.sign_workflow_request_ids.ids)],
            "context": {"create": False},
        }

    # Changes after sending (R119) -----------------------------------------------------
    def _sign_workflow_watched_in(self, vals):
        """R119: the watched fields that `vals` changes; a model may leave out
        values it writes itself that do not change what was signed."""
        return set(self._sign_workflow_watched_fields()) & set(vals)

    def write(self, vals):
        watched = self._sign_workflow_watched_in(vals)
        result = super().write(vals)
        if watched:
            self.env["sign.oca.request"]._sign_workflow_source_changed(self)
        return result
