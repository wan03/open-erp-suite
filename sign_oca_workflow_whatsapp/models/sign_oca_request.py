# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import re

from odoo import models

# R139: mail_gateway_whatsapp_document writes Meta's errors as "[<code>] <details>".
META_CODE = re.compile(r"^\[(\d+)\]")


class SignOcaRequest(models.Model):
    _inherit = "sign.oca.request"

    def _sign_workflow_event(
        self, event_type, signer=None, data=None, actor=None, doc_sha256=None
    ):
        """R139: a WhatsApp delivery failure carries Meta's error code."""
        if (
            event_type == "otp_delivery_failed"
            and isinstance(data, dict)
            and data.get("channel") == "whatsapp"
            and "error_code" not in data
        ):
            found = META_CODE.match(str(data.get("reason") or ""))
            if found:
                data = dict(data, error_code=int(found.group(1)))
        return super()._sign_workflow_event(
            event_type, signer=signer, data=data, actor=actor, doc_sha256=doc_sha256
        )
