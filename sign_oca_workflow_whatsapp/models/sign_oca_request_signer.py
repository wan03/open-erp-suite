# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The `whatsapp` code channel of a signer (specs/sign_oca_workflow.md R133,
R135, R136, R141), what the signer page shows of it, and the phone in the
evidence package (R80)."""

import json

from odoo import api, fields, models

from odoo.addons.sign_oca_workflow.models.internal import internal


class SignOcaRequestSigner(models.Model):
    _inherit = "sign.oca.request.signer"

    otp_delivery_status = fields.Selection(
        selection="_sign_workflow_delivery_statuses",
        string="Delivery of the last code",
        compute="_compute_otp_delivery_status",
        help="As the channel reports it. For WhatsApp, a code that was sent has not "
        "necessarily arrived: the status changes when Meta reports the delivery.",
    )

    # Channel (R133, R49) --------------------------------------------------------------
    @api.model
    def _sign_workflow_channels(self):
        return super()._sign_workflow_channels() + [
            ("whatsapp", self.env._("By WhatsApp"))
        ]

    def _sign_workflow_channel_name_whatsapp(self):
        """R50: the channel's name in sentences."""
        return self.env._("WhatsApp")

    @api.model
    def _sign_workflow_delivery_statuses(self):
        field = self.env["sign.oca.otp"]._fields["delivery_status"]
        return field._description_selection(self.env)

    def _compute_otp_delivery_status(self):
        for signer in self:
            otp = signer._sign_workflow_last_otp()
            signer.otp_delivery_status = otp.delivery_status if otp else False

    def _sign_workflow_last_otp(self, channel=None):
        self.ensure_one()
        if not self.id:
            return self.env["sign.oca.otp"]
        domain = [("signer_id", "=", self.id)]
        if channel:
            domain.append(("channel", "=", channel))
        return (
            self.env["sign.oca.otp"]
            .sudo()
            .search(domain, order="created_on desc, id desc", limit=1)
        )

    def _sign_workflow_destination_whatsapp(self):
        """R135: the contact's phone in E.164 (contact's country, else the
        company's), or an empty string."""
        self.ensure_one()
        partner = self.partner_id.sudo()
        if not partner.phone:
            return ""
        company = self.request_id.company_id or self.env.company
        country = partner.country_id or company.country_id
        return (
            partner._phone_format(number=partner.phone, country=country)
            or partner._phone_format(
                number=partner.phone, country=self.env.company.country_id
            )
            or ""
        )

    def _sign_workflow_channel_available_whatsapp(self):
        """R136: why a code cannot go by WhatsApp to this signer, or False."""
        self.ensure_one()
        env = self.env
        company = (self.request_id.company_id or env.company).sudo()
        gateway = company.sign_workflow_whatsapp_gateway_id
        template = company.sign_workflow_whatsapp_template_id
        if not gateway:
            return env._("no WhatsApp account is set for signing codes")
        if not template:
            return env._("no WhatsApp template is set for signing codes")
        if template.category != "authentication":
            return env._(
                "the WhatsApp template %(template)s is not an authentication template",
                template=template.template_name or template.name,
            )
        if template.state != "approved":
            states = dict(template._fields["state"]._description_selection(env))
            return env._(
                "the WhatsApp template %(template)s is not approved (state: %(state)s)",
                template=template.template_name or template.name,
                state=states.get(template.state, template.state),
            )
        if not self.partner_id.sudo().phone:
            return env._("the contact has no phone number")
        phone = self._sign_workflow_destination_whatsapp()
        if not phone:
            return env._(
                "the phone number %(phone)s of the contact is not valid",
                phone=self.partner_id.sudo().phone,
            )
        Consent = env["mail.whatsapp.consent"]
        consent = Consent._whatsapp_find(gateway.company_id, phone)
        reason = Consent._whatsapp_block_reason(gateway, consent, template)
        if reason:
            # Shown as is, inside R50's sentence that ends with its own period.
            return str(reason).rstrip(".")
        return False

    # Evidence package (R80) -----------------------------------------------------------
    def _sign_workflow_package_contact(self):
        values = super()._sign_workflow_package_contact()
        events = self.request_id.sudo().evidence_event_ids.filtered(
            lambda e: e.type == "otp_verified" and e.signer_id == self
        )
        for event in events:
            if json.loads(event.data or "{}").get("channel") == "whatsapp":
                values["phone"] = self._sign_workflow_destination_whatsapp()
                break
        return values

    # What the signer page shows (R140, R141) ------------------------------------------
    def _sign_workflow_whatsapp_failed(self):
        """The last WhatsApp code was not delivered, or none can be sent now."""
        self.ensure_one()
        otp = self._sign_workflow_last_otp()
        if otp and otp.state == "failed":
            return True
        if otp and otp.state == "active":
            return False
        return bool(self.sudo()._sign_workflow_channel_unavailable())

    def _sign_workflow_whatsapp_fallback(self):
        """R141: the signer may ask for the code by e-mail instead."""
        self.ensure_one()
        signer = self.sudo()
        return bool(
            signer.otp_channel == "whatsapp"
            and signer.request_id.company_id.sign_workflow_whatsapp_email_fallback
            and signer.partner_id.email
            and not signer.otp_verified_on
            and not self._sign_workflow_code_gate()
            and self._sign_workflow_whatsapp_failed()
        )

    def _sign_workflow_whatsapp_status_text(self, status):
        env = self._sign_workflow_texts()
        if status == "delivered":
            return env._("WhatsApp reports that the message reached your phone.")
        if status == "read":
            return env._("WhatsApp reports that the message was read.")
        if status == "failed":
            return env._("WhatsApp could not deliver the message.")
        return env._(
            "The message left for WhatsApp. WhatsApp has not confirmed yet that it "
            "arrived."
        )

    def _sign_workflow_whatsapp_info(self):
        """The WhatsApp part of the code panel, or False for other channels.

        A code that was sent is not shown as arrived: the page shows the delivery
        status as Meta reports it, and checks it again until it is final."""
        self.ensure_one()
        signer = self.sudo()
        if signer.otp_channel != "whatsapp":
            return False
        env = self._sign_workflow_texts()
        otp = self._sign_workflow_last_otp()
        failed = self._sign_workflow_whatsapp_failed()
        status = False
        if otp and otp.state in ("active", "failed"):
            status = "failed" if otp.state == "failed" else otp.delivery_status
        status_text = ""
        if status:
            status_text = self._sign_workflow_whatsapp_status_text(status)
        info = {
            "status": status,
            "status_text": status_text,
            "failed": failed,
            "final": not (otp and otp.state == "active" and status != "read"),
            "fallback": self._sign_workflow_whatsapp_fallback(),
            "fallback_label": env._("Send the code by e-mail"),
            "error": self._sign_workflow_not_delivered_message() if failed else "",
        }
        return info

    def _sign_workflow_page_info(self):
        info = super()._sign_workflow_page_info()
        whatsapp = self._sign_workflow_whatsapp_info()
        if whatsapp:
            info["code"]["whatsapp"] = whatsapp
        return info

    def _sign_workflow_send_code(self):
        # Other channels' answers stay exactly as sign_oca_workflow gives them.
        result = super()._sign_workflow_send_code()
        whatsapp = self._sign_workflow_whatsapp_info()
        if whatsapp:
            result["whatsapp"] = whatsapp
        return result

    def _sign_workflow_whatsapp_poll(self):
        """R140: the delivery status for the signer page."""
        self.ensure_one()
        error = self._sign_workflow_act_gate()
        if error:
            return {"error": error}
        return {"whatsapp": self._sign_workflow_whatsapp_info()}

    def _sign_workflow_code_by_email(self):
        """R141: the signer switches from WhatsApp to e-mail and gets a code.

        The limits of R45 still apply; when they refuse the code, nothing changes
        and the signer can try again."""
        self.ensure_one()
        request = self.request_id
        request._sign_workflow_lock()
        self.invalidate_recordset()
        error = self._sign_workflow_code_gate()
        if error:
            return {"error": error}
        if not self._sign_workflow_whatsapp_fallback():
            return {
                "error": self._sign_workflow_texts()._(
                    "The code cannot be sent by e-mail."
                )
            }
        Otp = self.env["sign.oca.otp"].sudo()
        before = Otp.search_count([("signer_id", "=", self.id)])
        with self.env.cr.savepoint() as savepoint:
            internal(self.sudo()).write({"otp_channel": "email"})
            request._sign_workflow_event(
                "otp_channel_changed",
                signer=self,
                actor="signer",
                data={"old": "whatsapp", "new": "email"},
            )
            result = self._sign_workflow_send_code()
            created = Otp.search_count([("signer_id", "=", self.id)]) > before
            if result.get("error") and not created:
                savepoint.rollback()
                self.env.invalidate_all()
                return {"error": result["error"]}
        self.invalidate_recordset()
        # The page leaves the WhatsApp part and shows where the e-mail went.
        result["whatsapp"] = False
        result["code_intro"] = self._sign_workflow_texts()._(
            "We will send a 6-digit code to %(destination)s.",
            destination=self.sudo().otp_destination_masked or "",
        )
        return result
