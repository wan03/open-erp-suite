# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""R82: the customer's address page. Without the task's own token it answers
404 and shows nothing."""

from odoo import http
from odoo.http import request
from odoo.tools import consteq, format_amount


class BTCPayRefundPortal(http.Controller):
    @staticmethod
    def _task_for_token(task_id, access_token):
        task = request.env["payment.btcpay.refund.task"].sudo().browse(task_id).exists()
        if (
            not task
            or not isinstance(access_token, str)
            or not access_token
            or not task.access_token
            or not consteq(task.access_token, access_token)
        ):
            return None
        return task

    @http.route(
        "/my/crypto-refund/<int:task_id>",
        type="http",
        auth="public",
        methods=["GET", "POST"],
        website=True,
        sitemap=False,
    )
    def btcpay_refund_address(self, task_id, access_token=None, **post):
        task = self._task_for_token(task_id, access_token)
        if not task:
            raise request.not_found()
        lang = task.partner_id.lang
        if lang:
            request.update_context(lang=lang)
            task = task.with_context(lang=lang)
        error = thanks = False
        if request.httprequest.method == "POST" and task.state == "waiting_address":
            error = self._btcpay_check_submission(task, post)
            if not error:
                thanks = task._btcpay_set_address(
                    post["address"].strip(), request.env.user
                )
                task.invalidate_recordset()
        return request.render(
            "payment_btcpay_refund.portal_refund_address",
            self._btcpay_page_values(task, access_token, error, thanks, post),
        )

    @staticmethod
    def _btcpay_check_submission(task, post):
        env = task.env
        address = (post.get("address") or "").strip()
        confirm = (post.get("address_confirm") or "").strip()
        if not address:
            return env._("Enter the address of your wallet.")
        if address != confirm:
            return env._("The addresses do not match.")
        if not post.get("confirmed"):
            return env._(
                "Confirm that the address is yours and belongs to the %(network)s "
                "network.",
                network=task.network or "",
            )
        return task._btcpay_address_error(address)

    @staticmethod
    def _btcpay_page_values(task, access_token, error, thanks, post):
        env = task.env
        states = dict(task._fields["state"]._description_selection(env))
        crypto = task.suggested_crypto_amount
        return {
            "task": task,
            "access_token": access_token,
            "error": error,
            "thanks": thanks,
            "address": (post.get("address") or "") if error else "",
            "amount": format_amount(env, task.amount, task.currency_id),
            "approx": task._btcpay_crypto_text(crypto) if crypto else False,
            "state_label": states.get(task.state, task.state),
            "warning": env._(
                "Give only a %(coin)s address on the %(network)s network. If the "
                "address belongs to another network, the money is lost and we "
                "cannot recover it.",
                coin=task.payment_method_id.name,
                network=task.network or "",
            ),
            "confirm_label": env._(
                "I confirm that this address is mine and belongs to the %(network)s "
                "network.",
                network=task.network or "",
            ),
        }
