# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Signer routes of the WhatsApp bridge (specs/sign_oca_workflow.md R140, R141).

They go through sign_oca_workflow's checks of the token, the throttle and the
browser session (R44, R94-R97) like the other steps of the signer page.
"""

from odoo import http

from odoo.addons.sign_oca_workflow.controllers.main import SignWorkflowPortal


class SignWorkflowWhatsAppPortal(SignWorkflowPortal):
    @http.route(
        "/sign_oca_workflow/code/status/<int:signer_id>/<string:access_token>",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def sign_workflow_code_status(self, signer_id, access_token):
        return self._sign_workflow_step(
            signer_id, access_token, lambda s: s._sign_workflow_whatsapp_poll()
        )

    @http.route(
        "/sign_oca_workflow/code/email/<int:signer_id>/<string:access_token>",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def sign_workflow_code_email(self, signer_id, access_token):
        return self._sign_workflow_step(
            signer_id, access_token, lambda s: s._sign_workflow_code_by_email()
        )
