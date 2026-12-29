# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import http
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.http import request

from odoo.addons.contract.controllers.main import PortalContract


class PortalContractPaymentMethod(PortalContract):
    @http.route(
        ["/my/contracts/<int:contract_id>/payment_method"],
        type="http",
        auth="user",
        methods=["POST"],
        website=True,
    )
    def portal_contract_payment_method(self, contract_id, token_id=None, **kw):
        """R37: the customer chooses the payment method of a contract."""
        contract = request.env["contract.contract"].browse(contract_id)
        try:
            # OCA's portal rule decides, for the signed-in user only.
            contract.check_access("read")
            contract_sudo = contract.sudo().exists()
            if not contract_sudo:
                raise MissingError(request.env._("This contract does not exist."))
        except (AccessError, MissingError):
            return request.redirect("/my")
        error = ""
        if (
            contract_sudo.contract_type != "sale"
            or not contract_sudo.charge_automatically
        ):
            error = request.env._("This contract is not charged automatically.")
        token = request.env["payment.token"]
        if not error:
            try:
                token = (
                    request.env["payment.token"]
                    .sudo()
                    .with_context(active_test=False)
                    .browse(int(token_id or 0))
                    .exists()
                )
            except ValueError:
                token = request.env["payment.token"]
            if not token:
                error = request.env._("Choose one of your payment methods.")
        if not error:
            try:
                contract_sudo._portal_set_payment_token(token)
            except ValidationError as exc:
                error = exc.args[0]
        if error:
            return request.render(
                "contract_payment_token.portal_payment_method_error",
                {"contract": contract_sudo, "error": error},
                status=400,
            )
        return request.redirect(f"{contract_sudo.access_url}#contract_payment_method")
