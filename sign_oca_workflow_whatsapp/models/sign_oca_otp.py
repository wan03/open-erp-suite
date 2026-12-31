# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Delivery of a signing code by WhatsApp and Meta's delivery statuses
(specs/sign_oca_workflow.md R137-R140).

The payload holds the code, so it lives only in this method's frame: it is not
logged, not posted in a conversation or a chatter, and not stored (R138). The code
record keeps Meta's message id and the delivery status only.
"""

from odoo import models

from odoo.addons.sign_oca_workflow.models.sign_oca_otp import (
    SignWorkflowDeliveryError,
)

# R140: how far each status goes; a status never goes back.
STATUS_RANK = {"pending": 0, "sent": 1, "delivered": 2, "read": 3}


class SignOcaOtp(models.Model):
    _inherit = "sign.oca.otp"

    def _sign_workflow_whatsapp_payload(self, template, phone, code):
        """R137: an authentication template of the copy-code kind; the code goes
        in the body and in the button."""
        parameters = [{"type": "text", "text": code}]
        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone,
            "type": "template",
            "template": {
                "name": template.template_name,
                "language": {"code": template.language},
                "components": [
                    {"type": "body", "parameters": list(parameters)},
                    {
                        "type": "button",
                        "sub_type": "url",
                        "index": "0",
                        "parameters": list(parameters),
                    },
                ],
            },
        }

    def _sign_workflow_deliver_whatsapp(self, code):
        """R49, R137, R139: one POST to Meta through the WhatsApp gateway."""
        self.ensure_one()
        signer = self.signer_id.sudo()
        reason = signer._sign_workflow_channel_available_whatsapp()
        if reason:
            raise SignWorkflowDeliveryError(reason)
        company = signer.request_id.company_id.sudo()
        gateway = company.sign_workflow_whatsapp_gateway_id
        template = company.sign_workflow_whatsapp_template_id
        phone = signer._sign_workflow_destination_whatsapp()
        service = self.env["mail.gateway.whatsapp"].sudo()
        try:
            wamid = service._whatsapp_post(
                gateway, self._sign_workflow_whatsapp_payload(template, phone, code)
            )
        except Exception as exc:  # noqa: BLE001 - every failure is R47's
            error = service._whatsapp_error(exc)
            raise SignWorkflowDeliveryError(error.reason) from None
        self.write({"provider_message_id": wamid, "delivery_status": "sent"})
        return True

    def _sign_workflow_whatsapp_status(self, status, failures=None):
        """R140: Meta's status of the message that carried this code."""
        self.ensure_one()
        if status == "failed":
            if self.delivery_status == "failed":
                return
            failures = failures or []
            reasons = []
            for failure in failures:
                details = (failure.get("error_data") or {}).get("details")
                text = details or failure.get("message") or failure.get("title")
                reasons.append(f"[{failure.get('code')}] {text or ''}".strip())
            reason = "; ".join(reasons) or self.env._("Not delivered")
            code = failures[0].get("code") if failures else None
            values = {"delivery_status": "failed", "failure_reason": reason[:500]}
            if self.state == "active":
                values["state"] = "failed"
            self.write(values)
            request = self.signer_id.request_id
            if request.state != "0_sent":
                # A closed evidence record gets nothing more.
                return
            data = {
                "channel": self.channel,
                "destination": self.destination_masked,
                "otp_id": self.id,
                "reason": reason[:500],
            }
            if isinstance(code, int):
                data["error_code"] = code
            request._sign_workflow_event(
                "otp_delivery_failed",
                signer=self.signer_id,
                actor="system",
                data=data,
            )
            return
        rank = STATUS_RANK.get(status)
        current = STATUS_RANK.get(self.delivery_status)
        if rank is None or current is None or rank <= current:
            return
        self.write({"delivery_status": status})
