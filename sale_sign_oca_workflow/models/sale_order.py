# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Quotations sent to sign (specs/sign_oca_workflow.md R122-R128)."""

import pytz

from odoo import api, fields, models
from odoo.exceptions import UserError

QUOTATION_STATES = ("draft", "sent")


class SaleOrder(models.Model):
    _name = "sale.order"
    _inherit = ["sale.order", "sign.oca.workflow.source.mixin"]

    # R128: the reference and state of the latest request.
    sign_workflow_status = fields.Char(
        string="Electronic signature", compute="_compute_sign_workflow_status"
    )

    @api.depends("sign_workflow_request_ids")
    def _compute_sign_workflow_status(self):
        Request = self.env["sign.oca.request"]
        states = dict(Request._fields["state"]._description_selection(self.env))
        for order in self:
            latest = order.sign_workflow_request_ids.sorted("id")[-1:]
            if not latest:
                order.sign_workflow_status = False
                continue
            reference = latest.workflow_ref or latest.name
            order.sign_workflow_status = (
                f"{reference} ({states.get(latest.state, latest.state)})"
            )

    # Hooks of the source mixin (R115, R122, R123) -------------------------------------
    def _sign_workflow_report(self):
        return self.env.ref("sale.action_report_saleorder")

    def _sign_workflow_default_signers(self):
        """R122: the customer at step 1 with the company's code channel; the
        salesperson for the company at step 2, without code, when the company
        signs its quotations."""
        self.ensure_one()
        lines = [
            {
                "role": self.env.ref("sign_oca_workflow.sign_role_cliente"),
                "partner": self.partner_id,
                "step": 1,
            }
        ]
        if self.company_id.sign_workflow_sale_company_signs and self.user_id:
            lines.append(
                {
                    "role": self.env.ref("sign_oca_workflow.sign_role_empresa"),
                    "partner": self.user_id.partner_id,
                    "step": 2,
                    "otp_channel": "none",
                }
            )
        return lines

    def _sign_workflow_watched_fields(self):
        """R123: what the signer agreed to. The salesperson is not part of it."""
        return [
            "order_line",
            "partner_id",
            "pricelist_id",
            "payment_term_id",
            "currency_id",
            "note",
            "validity_date",
            "client_order_ref",
            "date_order",
            "partner_invoice_id",
            "partner_shipping_id",
            "fiscal_position_id",
        ]

    def _sign_workflow_watched_in(self, vals):
        """R123: confirming the order sets its date to the confirmation time
        (Community); that is not a change to what the signer agreed to, for
        example when the customer pays while the request waits (R127)."""
        watched = super()._sign_workflow_watched_in(vals)
        if vals.get("state") == "sale":
            watched.discard("date_order")
        return watched

    def _sign_workflow_document_name(self):
        """R122: «Presupuesto %(nombre)s», in the signers' language (R146)."""
        self.ensure_one()
        env = self.with_context(lang=self.company_id._sign_workflow_lang()).env
        return env._("Quotation %(name)s", name=self.name)

    def _sign_workflow_document_reference(self):
        self.ensure_one()
        return self.name

    def _sign_workflow_document_date(self):
        """R117: the quotation's date, in the company's time zone (R5)."""
        self.ensure_one()
        if not self.date_order:
            return super()._sign_workflow_document_date()
        tz = self.company_id._sign_workflow_tz(self.user_id)
        return pytz.UTC.localize(self.date_order).astimezone(tz).date()

    def _sign_workflow_default_expiry(self):
        """R122: the quotation's expiration date, else the company default (R20)."""
        self.ensure_one()
        return self.validity_date or super()._sign_workflow_default_expiry()

    def _sign_workflow_company(self):
        self.ensure_one()
        return self.company_id

    # Sending (R116, R122) ---------------------------------------------------------
    def _sign_workflow_check_can_send(self):
        """R116, R122: only quotations, and one request waiting at a time."""
        self.ensure_one()
        order = self.sudo()
        if order.state not in QUOTATION_STATES:
            raise UserError(
                self.env._("Only quotations in draft or sent can be sent to sign.")
            )
        requests = self.env["sign.oca.request"]._sign_workflow_requests_of(
            order, states=["0_sent"]
        )
        if requests:
            raise UserError(
                self.env._(
                    "This quotation already has a signature request waiting for "
                    "signatures: %(ref)s.",
                    ref=requests[0].workflow_ref,
                )
            )
        return True

    def action_sign_workflow_send(self):
        self._sign_workflow_check_can_send()
        return super().action_sign_workflow_send()

    # Community's portal signature (R124) --------------------------------------------
    def _has_to_be_signed(self):
        """R124: while a request of the order waits for signatures, the portal does
        not offer Community's own signature as well."""
        self.ensure_one()
        if self.env["sign.oca.request"]._sign_workflow_requests_of(
            self, states=["0_sent"]
        ):
            return False
        return super()._has_to_be_signed()

    # Changes after sending (R119, R123) -------------------------------------------
    def _sign_workflow_lines_changed(self):
        """R123: a line of the order was added, changed or removed."""
        orders = self.filtered("id")
        if orders:
            self.env["sign.oca.request"]._sign_workflow_source_changed(orders)

    # Completion (R121, R126, R127) --------------------------------------------------
    def _sign_workflow_on_completed(self, request):
        self.ensure_one()
        order = self.sudo()
        signer = order._sign_workflow_customer_signer(request)
        if signer:
            values = {
                "signed_by": signer.partner_id.name,
                "signed_on": signer.signed_on,
            }
            image = order._sign_workflow_signature_image(request, signer)
            if image:
                values["signature"] = image
            order.write(values)
        order._sign_workflow_post_signed(request)
        confirmed, reason = order._sign_workflow_confirm_after_signing(request)
        data = {"confirmed": confirmed}
        if reason:
            data["not_confirmed_because"] = reason
        return data

    def _sign_workflow_customer_signer(self, request):
        """R126: the «Cliente» signer; else the signer of the order's customer; else
        the first signer."""
        signers = (
            request._sign_workflow_signers()
            .filtered("signed_on")
            .sorted(lambda s: (s._sign_workflow_step(), s.id))
        )
        role = self.env.ref("sign_oca_workflow.sign_role_cliente")
        customer = self.partner_id.commercial_partner_id
        for candidates in (
            signers.filtered(lambda s: s.role_id == role),
            signers.filtered(lambda s: s.partner_id.commercial_partner_id == customer),
            signers,
        ):
            if candidates:
                return candidates[0]
        return signers

    def _sign_workflow_signature_image(self, request, signer):
        """R126: the image of the signer's first signature field (base64)."""
        items = [
            (key, item)
            for key, item in (request.signatory_data or {}).items()
            if item.get("role_id") == signer.role_id.id
            and item.get("field_type") == "signature"
            and item.get("value")
        ]
        if not items:
            return False
        items.sort(
            key=lambda pair: (
                pair[1].get("page") or 0,
                pair[1].get("position_y") or 0,
                pair[1].get("position_x") or 0,
                int(pair[0]),
            )
        )
        value = str(items[0][1]["value"])
        return value.split(",", 1)[1] if "," in value else value

    def _sign_workflow_post_signed(self, request):
        """R126: a chatter note with the final document and the certificate."""
        Attachment = self.env["ir.attachment"].sudo()
        certificate = Attachment.search(
            [
                ("res_model", "=", request._name),
                ("res_id", "=", request.id),
                ("name", "=", f"Certificado {request.workflow_ref}.pdf"),
            ],
            order="id",
            limit=1,
        )
        attachments = [
            (request._sign_workflow_final_filename(), request._sign_workflow_data_raw())
        ]
        if certificate:
            attachments.append((certificate.name, certificate.raw))
        env = request._sign_workflow_es().env
        body = env._(
            "Quotation signed electronically (%(ref)s).", ref=request.workflow_ref
        )
        return self._sign_workflow_quiet().message_post(
            body=body,
            message_type="comment",
            subtype_xmlid="mail.mt_note",
            attachments=attachments,
        )

    def _sign_workflow_confirm_after_signing(self, request):
        """R127: confirm when the company asks for it, the order is still a
        quotation, it is not past its expiration date and it need not be paid
        first. Returns (confirmed, why not)."""
        self.ensure_one()
        if not self.company_id.sign_workflow_sale_confirm:
            return False, "setting"
        if self.state not in QUOTATION_STATES:
            return False, "state"
        if self.validity_date and self.validity_date < request._sign_workflow_today():
            env = request._sign_workflow_es().env
            self._sign_workflow_quiet().activity_schedule(
                "mail.mail_activity_data_todo",
                summary=env._(
                    "Signing was completed after the quotation's expiration date"
                ),
                user_id=(self.user_id or request.user_id).id,
            )
            return False, "validity"
        if self._has_to_be_paid():
            return False, "payment"
        # As when the customer signs in the portal: confirm and send Community's
        # confirmation e-mail.
        self._validate_order()
        return True, None

    def _sign_workflow_quiet(self):
        """From a signer's page the author would be the public user, who has no
        address to send Odoo's "activity assigned" e-mail from."""
        if self.env.user._is_public():
            return self.with_context(mail_activity_quick_update=True)
        return self
