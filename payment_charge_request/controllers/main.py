# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The public page of a charge (specs/payment_charge_request.md, section C).

Security notes (R30-R34, R45, R100d):
- the key is the only input that selects a charge; it is looked up as
  superuser and nothing else of the database is read on its behalf;
- amount, currency, customer and company always come from the charge;
- every answer, including the 404 page, carries no-store and no-index headers;
- the payment route checks the CSRF token, the posted keys, the provider and
  the payment method, and locks the charge row so two payments started at the
  same time cannot both take the full payable amount.
"""

import json
import logging

from markupsafe import Markup
from werkzeug.exceptions import BadRequest

from odoo import http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

from odoo.addons.payment.controllers.portal import PaymentPortal

_logger = logging.getLogger(__name__)

SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
}
# R45.3: the keys Community's transaction routes accept, plus the charge's.
COMMUNITY_KEYS = (
    "provider_id",
    "payment_method_id",
    "token_id",
    "amount",
    "flow",
    "tokenization_requested",
    "landing_route",
    "is_validation",
    "csrf_token",
)
# Community's payment form always sends its access token; the charge's key is
# what authenticates here, so it is accepted and ignored.
IGNORED_KEYS = ("access_token",)
DEFAULT_IGNORED_AGENTS = (
    "bot,crawler,spider,preview,facebookexternalhit,meta-externalfetcher,whatsapp,"
    "telegrambot,slackbot,discordbot,twitterbot,linkedinbot,skypeuripreview"
)


class ChargeRequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


class PaymentChargeRequestController(http.Controller):
    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _secure(response):
        for name, value in SECURITY_HEADERS.items():
            response.headers[name] = value
        return response

    def _not_found(self):
        """R32: one generic answer for any unknown key."""
        env = request.env(context=dict(request.env.context, lang=self._fallback_lang()))
        html = env["ir.qweb"]._render(
            "payment_charge_request.charge_page_not_found",
            {"message": env._("This link is not valid.")},
        )
        response = request.make_response(
            html, headers=[("Content-Type", "text/html; charset=utf-8")], status=404
        )
        return self._secure(response)

    @staticmethod
    def _installed_langs():
        return {code for code, _name in request.env["res.lang"].sudo().get_installed()}

    def _fallback_lang(self):
        """R32, R35: the page of an unknown key does not depend on the key;
        Spanish when installed, else English."""
        installed = self._installed_langs()
        for code in ("es_419", "es_DO", "es_ES"):
            if code in installed:
                return code
        return "en_US"

    @staticmethod
    def _page_lang(charge):
        """R35: the customer's language, else the website's, else Spanish,
        else English."""
        installed = {
            code for code, _name in request.env["res.lang"].sudo().get_installed()
        }
        candidates = [charge.partner_id.lang]
        if "website" in request.env:
            website = (
                request.env["website"]
                .sudo()
                .search([("company_id", "=", charge.company_id.id)], limit=1)
            )
            candidates.append(website.default_lang_id.code)
        candidates += ["es_419", "es_ES", "en_US"]
        for code in candidates:
            if code and code in installed:
                return code
        return "en_US"

    def _json_response(self, status, result=None, error=None):
        body = {"jsonrpc": "2.0", "id": None}
        if error is not None:
            body["error"] = {
                "code": status,
                "message": error,
                "data": {"name": "odoo.exceptions.UserError", "message": error},
            }
        else:
            body["result"] = result
        response = request.make_response(
            json.dumps(body),
            headers=[("Content-Type", "application/json")],
            status=status,
        )
        return self._secure(response)

    # ------------------------------------------------------------------ page

    @http.route(
        "/cobro/<string:key>",
        type="http",
        auth="public",
        methods=["GET"],
        website=True,
        sitemap=False,
    )
    def charge_page(self, key, **kwargs):
        """R31, R42-R44."""
        charge = request.env["payment.charge.request"]._get_by_key(key)
        if not charge:
            return self._not_found()
        lang = self._page_lang(charge)
        request.update_context(lang=lang)
        charge = charge.with_context(lang=lang)
        values = self._page_values(charge, key)
        response = request.render("payment_charge_request.charge_page", values)
        return self._secure(response)

    def _page_values(self, charge, key):
        page_state = charge._get_page_state()
        providers = charge._get_offered_providers()
        values = {
            "charge": charge,
            "summary": charge._get_summary_values(providers=providers),
            "page_state": page_state,
            "page_state_text": charge._get_page_state_text(page_state),
            "res_company": charge.company_id,
            "key": key,
        }
        if page_state:
            return values
        currency = charge.currency_id
        methods = charge._get_offered_methods(providers, charge.partner_id, currency)
        minimum, maximum = charge._get_partial_bounds()
        in_progress = currency.compare_amounts(charge.amount_in_progress, 0) > 0
        values.update(
            {
                "in_progress_text": charge.env._(
                    "There is a payment of %(amount)s in progress.",
                    amount=charge._format_amount(charge.amount_in_progress),
                )
                if in_progress
                else False,
                "partial": charge.allow_partial,
                "partial_min": minimum,
                "partial_max": maximum,
                # Community's payment form (payment.form).
                "reference_prefix": charge.name,
                "amount": charge.amount_payable,
                "currency": currency,
                # R34: nothing about the customer on the page; the server
                # takes the partner from the charge.
                "partner_id": False,
                "providers_sudo": providers,
                "payment_methods_sudo": methods,
                "tokens_sudo": request.env["payment.token"],
                "availability_report": {},
                "show_tokenize_input_mapping": dict.fromkeys(providers.ids, False),
                "transaction_route": f"/cobro/{key}/pagar",
                "landing_route": f"/cobro/{key}",
                "access_token": "",
                "mode": "payment",
                "allow_token_selection": False,
            }
        )
        return values

    # ------------------------------------------------------------------ opened

    @http.route(
        "/cobro/<string:key>/visto",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        sitemap=False,
    )
    def charge_seen(self, key, **kwargs):
        """R47: count an opening, unless the visitor is internal or a bot."""
        charge = request.env["payment.charge.request"]._get_by_key(key)
        if not charge:
            return self._not_found()
        if not request.env.user._is_internal() and not self._is_ignored_agent():
            charge._register_opening()
        response = request.make_response("", status=204)
        return self._secure(response)

    @staticmethod
    def _is_ignored_agent():
        agent = (request.httprequest.headers.get("User-Agent") or "").lower()
        words = (
            request.env["ir.config_parameter"]
            .sudo()
            .get_param(
                "payment_charge_request.ignored_user_agents", DEFAULT_IGNORED_AGENTS
            )
        )
        return any(
            word.strip().lower() in agent
            for word in (words or "").split(",")
            if word.strip()
        )

    # ------------------------------------------------------------------ pay

    @http.route(
        "/cobro/<string:key>/pagar",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        sitemap=False,
    )
    def charge_pay(self, key, **kwargs):
        """R45. Answers in JSON-RPC form, as Community's payment form expects,
        with real HTTP status codes."""
        charge = request.env["payment.charge.request"]._get_by_key(key)
        if not charge:
            return self._json_response(404, error="Not Found")
        charge = charge.with_context(lang=self._page_lang(charge))
        try:
            params = self._read_params()
            result = self._start_payment(charge, key, params)
        except ChargeRequestError as error:
            return self._json_response(error.status, error=error.message)
        except (UserError, ValidationError) as error:
            request.env.cr.rollback()
            return self._json_response(400, error=str(error.args[0]))
        return self._json_response(200, result=result)

    def _read_params(self):
        try:
            data = json.loads(request.httprequest.get_data(as_text=True) or "{}")
        except ValueError as error:
            raise ChargeRequestError(400, "Bad Request") from error
        if not isinstance(data, dict):
            raise ChargeRequestError(400, "Bad Request")
        params = data.get("params", data)
        if not isinstance(params, dict):
            raise ChargeRequestError(400, "Bad Request")
        return params

    def _start_payment(self, charge, key, params):
        env = charge.env
        # CSRF, as Community's own routes (R45).
        if not request.validate_csrf(params.get("csrf_token")):
            raise ChargeRequestError(400, "Bad Request: invalid CSRF token")
        # R45.3: only Community's keys.
        allowed = set(COMMUNITY_KEYS) | set(IGNORED_KEYS)
        rejected = set(params) - allowed
        if rejected:
            raise ChargeRequestError(
                400, "Bad Request: unexpected keys: " + ", ".join(sorted(rejected))
            )
        if params.get("is_validation") or params.get("token_id"):
            raise ChargeRequestError(400, "Bad Request")
        flow = params.get("flow")
        if flow not in ("direct", "redirect"):
            raise ChargeRequestError(400, "Bad Request: flow")
        # Two payments at once: lock the charge's row until the end of the
        # transaction. Starts on the same charge run one after the other, and
        # if another transaction changed the charge meanwhile (a payment
        # confirmed, for example), the lock fails with a serialization error
        # and Odoo retries the whole request on fresh data. Two customers who
        # both complete a payment are still possible; R84 flags the
        # over-payment.
        env.cr.execute(
            "SELECT id FROM payment_charge_request WHERE id = %s FOR UPDATE",
            (charge.id,),
        )
        charge.invalidate_recordset()
        charge.transaction_ids.invalidate_recordset()
        # R45.2.
        page_state = charge._get_page_state()
        if page_state and page_state != "no_provider":
            raise ChargeRequestError(409, charge._get_page_state_text(page_state))
        amount = self._payment_amount(charge, params.get("amount"))
        # R45.5.
        providers = charge._get_offered_providers(amount=amount)
        provider_id = self._as_int(params.get("provider_id"))
        provider = providers.filtered(lambda p: p.id == provider_id)
        if not provider:
            raise ChargeRequestError(400, "Bad Request: payment method not offered")
        methods = charge._get_offered_methods(
            provider, charge.partner_id, charge.currency_id
        )
        method_id = self._as_int(params.get("payment_method_id"))
        method = methods.filtered(lambda m: m.id == method_id)
        if not method:
            raise ChargeRequestError(400, "Bad Request: payment method not offered")
        # R45.6.
        portal = PaymentPortal()
        tx_sudo = portal._create_transaction(
            provider_id=provider.id,
            payment_method_id=method.id,
            token_id=None,
            amount=amount,
            currency_id=charge.currency_id.id,
            partner_id=charge.partner_id.id,
            flow=flow,
            tokenization_requested=False,
            landing_route=f"/cobro/{key}",
            reference_prefix=charge.name,
            is_validation=False,
            custom_create_values=charge._prepare_transaction_values(),
        )
        if tx_sudo.tokenize:
            tx_sudo.tokenize = False
        return tx_sudo._get_processing_values()

    @staticmethod
    def _as_int(value):
        try:
            return int(value)
        except (TypeError, ValueError, OverflowError):
            return None

    def _payment_amount(self, charge, posted):
        """R45.4, R43: the amount comes from the charge; a posted amount is
        only a choice within the partial-payment bounds."""
        currency = charge.currency_id
        payable = charge.amount_payable
        if posted in (None, ""):
            return payable
        try:
            value = currency.round(float(posted))
        except (TypeError, ValueError, OverflowError) as error:
            raise ChargeRequestError(400, "Bad Request: amount") from error
        if value != value or value in (float("inf"), float("-inf")):
            raise ChargeRequestError(400, "Bad Request: amount")
        if not charge.allow_partial:
            if currency.compare_amounts(value, payable) != 0:
                raise ChargeRequestError(400, "Bad Request: amount")
            return payable
        minimum, maximum = charge._get_partial_bounds()
        if (
            currency.compare_amounts(value, minimum) < 0
            or currency.compare_amounts(value, maximum) > 0
        ):
            raise ChargeRequestError(
                400,
                charge.env._(
                    "The amount must be between %(min)s and %(max)s.",
                    min=charge._format_amount(minimum),
                    max=charge._format_amount(maximum),
                ),
            )
        return value

    # ------------------------------------------------------------------ QR

    @http.route(
        "/payment_charge_request/qr/<int:charge_id>",
        type="http",
        auth="user",
        methods=["GET"],
        sitemap=False,
    )
    def charge_qr(self, charge_id, **kwargs):
        """R20.2: the QR code alone, full screen, for the customer's camera."""
        charge = request.env["payment.charge.request"].browse(charge_id).exists()
        if not charge:
            raise BadRequest()
        charge.check_access("read")
        png = charge._get_qr_png(charge.public_url, 600).decode()
        html = request.env["ir.qweb"]._render(
            "payment_charge_request.charge_qr_page",
            {"charge": charge, "qr_src": Markup(f"data:image/png;base64,{png}")},
        )
        response = request.make_response(
            html, headers=[("Content-Type", "text/html; charset=utf-8")]
        )
        return self._secure(response)
