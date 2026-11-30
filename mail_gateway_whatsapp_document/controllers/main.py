# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import hashlib
import hmac
import json
import logging

from odoo.http import request, route

from odoo.addons.mail_gateway.controllers.gateway import GatewayController

_logger = logging.getLogger(__name__)


class WhatsAppGatewayController(GatewayController):
    """R1, R2, R3, R4: hardened WhatsApp webhook."""

    @route()
    def post_update(self, usage, token, *args, **kwargs):
        if usage != "whatsapp":
            return super().post_update(usage, token, *args, **kwargs)
        if request.httprequest.method == "GET":
            return self._whatsapp_handshake(token, **kwargs)
        return self._whatsapp_notification(token)

    @staticmethod
    def _whatsapp_answer(status, body=None):
        if body is None:
            return request.make_json_response({}, status=status)
        response = request.make_response(body, [("Content-Type", "text/plain")])
        response.status_code = status
        return response

    def _whatsapp_gateway_data(self, token):
        Gateway = request.env["mail.gateway"].sudo()
        return Gateway._get_gateway(
            token, gateway_type="whatsapp", state="integrated"
        ) or Gateway._get_gateway(token, gateway_type="whatsapp", state="pending")

    def _whatsapp_handshake(self, token, **kwargs):
        """R4: answer Meta's verification whether pending or integrated."""
        data = self._whatsapp_gateway_data(token)
        if not data:
            return self._whatsapp_answer(403)
        gateway = request.env["mail.gateway"].sudo().browse(data["id"])
        expected = gateway.whatsapp_security_key or ""
        given = kwargs.get("hub.verify_token") or ""
        if (
            not expected
            or kwargs.get("hub.mode") != "subscribe"
            or not hmac.compare_digest(given.encode(), expected.encode())
        ):
            _logger.warning(
                "WhatsApp verification refused for gateway %s", gateway.name
            )
            return self._whatsapp_answer(403)
        if gateway.integrated_webhook_state != "integrated":
            gateway.integrated_webhook_state = "integrated"
        return self._whatsapp_answer(200, kwargs.get("hub.challenge") or "")

    def _whatsapp_notification(self, token):
        Gateway = request.env["mail.gateway"].sudo()
        data = Gateway._get_gateway(token, gateway_type="whatsapp", state="integrated")
        if not data:
            # R2
            _logger.warning("No integrated WhatsApp gateway for this webhook key")
            return self._whatsapp_answer(404)
        gateway = Gateway.browse(data["id"])
        raw = request.httprequest.get_data()
        if not self._whatsapp_signature_valid(data.get("webhook_secret"), raw):
            # R1
            _logger.warning(
                "WhatsApp notification with an invalid signature refused for "
                "gateway %s",
                gateway.name,
            )
            return self._whatsapp_answer(403)
        try:
            update = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            _logger.warning(
                "WhatsApp notification for gateway %s is not JSON", gateway.name
            )
            return self._whatsapp_answer(400)
        request.update_env(user=data["webhook_user_id"])
        service = request.env["mail.gateway.whatsapp"].with_context(
            no_gateway_notification=True
        )
        if (
            data.get("company_id")
            and data["company_id"] in request.env.user.company_ids.ids
        ):
            service = service.with_company(data["company_id"])
        service._receive_update(
            service.env["mail.gateway"].sudo().browse(data["id"]), update
        )
        return self._whatsapp_answer(200)

    @staticmethod
    def _whatsapp_signature_valid(secret, raw):
        """R1: constant-time HMAC-SHA256 check of the raw body."""
        header = request.httprequest.headers.get("X-Hub-Signature-256") or ""
        if not secret or not header.startswith("sha256="):
            return False
        digest = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        return hmac.compare_digest(header.encode(), f"sha256={digest}".encode())
