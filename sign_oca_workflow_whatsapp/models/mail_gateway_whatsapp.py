# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class MailGatewayWhatsappService(models.AbstractModel):
    _inherit = "mail.gateway.whatsapp"

    def _whatsapp_receive_status(self, gateway, info):
        """R140: statuses of the messages that carried a signing code; every
        other message is left to the WhatsApp modules."""
        wamid = info.get("id") if isinstance(info, dict) else False
        if wamid:
            otp = (
                self.env["sign.oca.otp"]
                .sudo()
                .search(
                    [
                        ("provider_message_id", "=", wamid),
                        ("channel", "=", "whatsapp"),
                    ],
                    limit=1,
                )
            )
            if otp and gateway.company_id in (
                otp.company_id,
                self.env["res.company"],
            ):
                # R78, R140: the address and browser of this call are Meta's,
                # not the signer's: events written now leave them empty.
                otp = otp.with_context(sign_workflow_webhook=True)
                otp._sign_workflow_whatsapp_status(
                    info.get("status"), info.get("errors") or []
                )
                return
        return super()._whatsapp_receive_status(gateway, info)
