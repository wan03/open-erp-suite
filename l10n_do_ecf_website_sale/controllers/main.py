import re

from werkzeug.exceptions import NotFound

from odoo.exceptions import AccessError, MissingError
from odoo.http import request, route

from odoo.addons.website_sale.controllers.delivery import Delivery
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.addons.website_sale.controllers.payment import PaymentPortal

from ..const import FISCAL_RECEIPT_ROUTE, FISCAL_RECEIPT_SUBMIT_ROUTE, LEGAL_NAME_MAX

ID_CHARACTERS = re.compile(r"^[0-9\s-]*$")
RECONFIRM_URL = f"{FISCAL_RECEIPT_ROUTE}?reconfirm=1"


def _reconfirm_message():
    return request.env._("Please confirm your fiscal receipt details again.")


def _reconfirm_needed(order_sudo):
    """R15, R22: drop a kind that no longer applies, then tell whether the order
    must go back to the fiscal receipt step."""
    if not order_sudo or order_sudo.state != "draft":
        return False
    order_sudo._l10n_do_ecf_ws_clear_receipt()
    return order_sudo._l10n_do_ecf_ws_needs_reconfirmation()


class WebsiteSaleFiscalReceipt(WebsiteSale):
    # ------------------------------------------------------------------
    # The step (R15-R21, R29, R31)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_ws_step_redirection(self, order_sudo):
        """R15, R31: 404 outside e-CF websites; back to the cart or the address
        step as Community's steps do; past the step for foreign billing."""
        if not request.website._l10n_do_ecf_ws_is_ecf():
            raise NotFound()
        if not order_sudo or order_sudo.state != "draft" or not order_sudo.order_line:
            return request.redirect("/shop/cart")
        if redirection := self._check_cart(order_sudo):
            return redirection
        if order_sudo._is_anonymous_cart() or self._check_addresses(order_sudo):
            return request.redirect("/shop/checkout")
        if not order_sudo._l10n_do_ecf_ws_needs_receipt():
            return request.redirect("/shop/payment")
        return None

    def _l10n_do_ecf_ws_parse_id(self, raw):
        """R17: digits, spaces and dashes are accepted; the digits are kept."""
        raw = (raw or "").strip()
        Partner = request.env["res.partner"]
        if not ID_CHARACTERS.match(raw):
            return None
        digits = Partner._l10n_do_ecf_ws_digits(raw)
        return digits if Partner._l10n_do_ecf_ws_is_valid_buyer_id(digits) else None

    def _l10n_do_ecf_ws_parse_name(self, raw):
        name = " ".join((raw or "").split())
        return name if 0 < len(name) <= LEGAL_NAME_MAX else None

    def _l10n_do_ecf_ws_defaults(self, order_sudo):
        """R16-R20: what the step shows before the customer changes anything."""
        commercial = order_sudo.partner_invoice_id.commercial_partner_id
        commercial_vat = commercial._l10n_do_ecf_ws_digits(commercial.vat)
        valid_vat = commercial._l10n_do_ecf_ws_valid_buyer_id()
        kind = order_sudo.l10n_do_ecf_receipt_kind
        if not kind:
            # R16
            taxpayer = commercial.l10n_do_ecf_fiscal_category == "taxpayer"
            kind = "31" if valid_vat and taxpayer else "32"
        confirmed = order_sudo.l10n_do_ecf_receipt_kind
        if confirmed == "31" and order_sudo.l10n_do_ecf_receipt_vat:
            credit_vat = order_sudo.l10n_do_ecf_receipt_vat
            credit_name = order_sudo.l10n_do_ecf_receipt_name
        else:
            # R17: from the billing address.
            credit_vat = commercial_vat
            credit_name = (
                order_sudo.partner_invoice_id.company_name or commercial.name or ""
            )
        if confirmed == "32" and order_sudo.l10n_do_ecf_receipt_vat:
            consumer_vat = order_sudo.l10n_do_ecf_receipt_vat
            consumer_name = order_sudo.l10n_do_ecf_receipt_name
        else:
            consumer_vat = valid_vat
            consumer_name = commercial.name or ""
        return {
            "receipt_kind": kind,
            "credit_vat": credit_vat,
            "credit_name": credit_name,
            "consumer_vat": consumer_vat,
            "consumer_name": consumer_name,
        }

    def _l10n_do_ecf_ws_render(self, order_sudo, form, errors=None, reconfirm=False):
        commercial = order_sudo.partner_invoice_id.commercial_partner_id
        commercial_vat = commercial._l10n_do_ecf_ws_digits(commercial.vat)
        has_posted = commercial._l10n_do_ecf_ws_has_posted_invoices()
        # R19 case 1: the customer's own company; the legal name is its name.
        credit_name_locked = bool(
            commercial_vat
            and request.env["res.partner"]._l10n_do_ecf_ws_digits(form["credit_vat"])
            == commercial_vat
        )
        if credit_name_locked:
            form = dict(form, credit_name=commercial.name)
        consumer_name = commercial.name if has_posted else form["consumer_name"]
        values = {
            "website_sale_order": order_sudo,
            "order": order_sudo,
            "form": dict(form, consumer_name=consumer_name),
            "errors": errors or {},
            "reconfirm": reconfirm,
            "needs_buyer_id": order_sudo._l10n_do_ecf_ws_needs_buyer_id(),
            "commercial_vat": commercial_vat,
            "credit_name_locked": credit_name_locked,
            "consumer_vat_locked": bool(commercial._l10n_do_ecf_ws_valid_buyer_id()),
            "consumer_name_locked": has_posted,
            "legal_name_max": LEGAL_NAME_MAX,
            "post_url": FISCAL_RECEIPT_SUBMIT_ROUTE,
        }
        values.update(self._l10n_do_ecf_ws_step_values())
        return request.render("l10n_do_ecf_website_sale.fiscal_receipt", values)

    def _l10n_do_ecf_ws_step_values(self):
        """Community's checkout step values, which it reads from the request path
        (also right after the form is posted to the submit URL)."""
        path = request.httprequest.path
        request.httprequest.path = FISCAL_RECEIPT_ROUTE
        try:
            return request.website._get_checkout_step_values()
        finally:
            request.httprequest.path = path

    @route(
        FISCAL_RECEIPT_ROUTE,
        type="http",
        methods=["GET"],
        auth="public",
        website=True,
        sitemap=False,
    )
    def l10n_do_ecf_ws_fiscal_receipt(self, reconfirm=None, **kwargs):
        order_sudo = request.cart
        if redirection := self._l10n_do_ecf_ws_step_redirection(order_sudo):
            return redirection
        return self._l10n_do_ecf_ws_render(
            order_sudo,
            self._l10n_do_ecf_ws_defaults(order_sudo),
            reconfirm=bool(reconfirm),
        )

    def _l10n_do_ecf_ws_invalid_id(self):
        return request.env._("Enter a valid RNC (9 digits) or cédula (11 digits).")

    def _l10n_do_ecf_ws_submit_tax_credit(self, order_sudo, post):
        """R17, R19: validate, then confirm a tax credit invoice. Return errors."""
        errors = {}
        commercial = order_sudo.partner_invoice_id.commercial_partner_id
        vat = self._l10n_do_ecf_ws_parse_id(post.get("credit_vat"))
        if not vat:
            errors["credit_vat"] = self._l10n_do_ecf_ws_invalid_id()
        if vat and vat == commercial._l10n_do_ecf_ws_digits(commercial.vat):
            name = commercial.name  # R19 case 1
        else:
            name = self._l10n_do_ecf_ws_parse_name(post.get("credit_name"))
            if not name:
                errors["credit_name"] = request.env._(
                    "Enter the legal name (1 to 150 characters)."
                )
        if not errors:
            order_sudo._l10n_do_ecf_ws_confirm_tax_credit(vat, name)
        return errors

    def _l10n_do_ecf_ws_submit_consumer(self, order_sudo, post):
        """R18, R20: validate, then confirm a consumer invoice. Return errors."""
        if not order_sudo._l10n_do_ecf_ws_needs_buyer_id():
            order_sudo._l10n_do_ecf_ws_confirm_consumer()
            return {}
        errors = {}
        commercial = order_sudo.partner_invoice_id.commercial_partner_id
        vat = commercial._l10n_do_ecf_ws_valid_buyer_id()
        if not vat:
            vat = self._l10n_do_ecf_ws_parse_id(post.get("consumer_vat"))
            if not vat:
                errors["consumer_vat"] = self._l10n_do_ecf_ws_invalid_id()
        if commercial._l10n_do_ecf_ws_has_posted_invoices():
            name = commercial.name
        else:
            name = self._l10n_do_ecf_ws_parse_name(post.get("consumer_name"))
            if not name:
                errors["consumer_name"] = request.env._(
                    "Enter the full name or legal name (1 to 150 characters)."
                )
        if not errors:
            order_sudo._l10n_do_ecf_ws_confirm_consumer(vat, name)
        return errors

    @route(
        FISCAL_RECEIPT_SUBMIT_ROUTE,
        type="http",
        methods=["POST"],
        auth="public",
        website=True,
        sitemap=False,
    )
    def l10n_do_ecf_ws_fiscal_receipt_submit(self, **post):
        # R29: the current website cart only; ids sent by the browser are ignored.
        order_sudo = request.cart
        if redirection := self._l10n_do_ecf_ws_step_redirection(order_sudo):
            return redirection
        form = dict(self._l10n_do_ecf_ws_defaults(order_sudo))
        for key in form:
            if key in post:
                form[key] = post[key]
        kind = post.get("receipt_kind")
        if kind == "31":
            errors = self._l10n_do_ecf_ws_submit_tax_credit(order_sudo, post)
        elif kind == "32":
            errors = self._l10n_do_ecf_ws_submit_consumer(order_sudo, post)
        else:
            errors = {
                "receipt_kind": request.env._("Choose the fiscal receipt you need.")
            }
            form["receipt_kind"] = form.get("receipt_kind") or "32"
        if errors:
            if kind in ("31", "32"):
                form["receipt_kind"] = kind
            return self._l10n_do_ecf_ws_render(order_sudo, form, errors=errors)
        return request.redirect(
            self._l10n_do_ecf_ws_step_values()["next_website_checkout_step_href"]
            or "/shop/payment"
        )

    # ------------------------------------------------------------------
    # Checks before payment (R22)
    # ------------------------------------------------------------------

    @route()
    def shop_payment(self, **post):
        order_sudo = request.cart
        if (
            order_sudo
            and not self._check_cart_and_addresses(order_sudo)
            and _reconfirm_needed(order_sudo)
        ):
            return request.redirect(RECONFIRM_URL)
        return super().shop_payment(**post)

    @route()
    def shop_payment_validate(self, sale_order_id=None, **post):
        # Free orders are confirmed here without a transaction: same check.
        if sale_order_id is None and _reconfirm_needed(request.cart):
            return request.redirect(RECONFIRM_URL)
        return super().shop_payment_validate(sale_order_id=sale_order_id, **post)


class PaymentPortalFiscalReceipt(PaymentPortal):
    @route()
    def shop_payment_transaction(self, order_id, access_token, **kwargs):
        # R22: no transaction for an order whose fiscal receipt must be confirmed.
        try:
            order_sudo = self._document_check_access(
                "sale.order", order_id, access_token
            )
        except (AccessError, MissingError):
            order_sudo = None  # super() raises the right error.
        if order_sudo and _reconfirm_needed(order_sudo):
            return {
                "state": "error",
                "state_message": _reconfirm_message(),
                "redirect": RECONFIRM_URL,
            }
        return super().shop_payment_transaction(order_id, access_token, **kwargs)


class DeliveryFiscalReceipt(Delivery):
    def _order_summary_values(self, order, **kwargs):
        # EXTENDS website_sale (R12): the tax group rows, redrawn by
        # static/src/interactions/checkout_tax_groups.esm.js.
        values = super()._order_summary_values(order, **kwargs)
        if order.website_id and order.website_id._l10n_do_ecf_ws_is_do():
            values["l10n_do_ecf_website_sale.tax_group_rows"] = request.env[
                "ir.ui.view"
            ]._render_template(
                "l10n_do_ecf_website_sale.tax_group_rows",
                {"website_sale_order": order},
            )
        return values
