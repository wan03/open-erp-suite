# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

from ..tools.text import normalize_keyword

# Spec section 3: Graph API versions and the last day they work.
GRAPH_API_END_DATES = {
    23: "2027-10-08",
}
GRAPH_API_FIRST_SAFE_VERSION = 24

# Fields a gateway picker's domain may use when it runs as superuser.
PICKER_DOMAIN_FIELDS = {"id", "name", "display_name", "gateway_type"}


class MailGateway(models.Model):
    _inherit = "mail.gateway"

    # R59: Meta's latest version on 2026-11-30 (Q7)
    whatsapp_version = fields.Char(default="27.0")
    whatsapp_version_warning = fields.Char(compute="_compute_whatsapp_version_warning")
    whatsapp_consent_policy = fields.Selection(
        [
            ("all_templates", "Every template needs an opt-in"),
            ("marketing", "Only marketing templates need an opt-in"),
        ],
        string="Consent policy",
        default="all_templates",
        required=True,
        help="Under both policies an opt-out blocks every template, and free "
        "messages inside an open service window are always allowed.",
    )
    whatsapp_optout_keywords = fields.Char(
        string="Opt-out keywords",
        default="STOP, BAJA, CANCELAR",
        help="Comma-separated words. A customer message made only of one of them "
        "records an opt-out.",
    )
    whatsapp_optin_keywords = fields.Char(
        string="Opt-in keywords",
        default="START, ALTA",
        help="Comma-separated words. A customer message made only of one of them "
        "records an opt-in.",
    )
    whatsapp_optout_reply = fields.Text(
        string="Opt-out confirmation",
        help="When set, this text is sent back after a customer opts out by keyword.",
    )
    # S1-R1 (specs/mail_gateway_whatsapp_helpdesk.md): what a message that
    # reaches no document creates. Other modules add values with
    # selection_add and ondelete={"<value>": "set default"}, and a handler
    # named _whatsapp_incoming_document_<value> on mail.gateway.whatsapp.
    whatsapp_route = fields.Selection(
        [("none", "Only in the conversation")],
        string="New messages without a document",
        required=True,
        default="none",
        help="One number serves sales or support, never both. For both, use two "
        "numbers.",
    )
    whatsapp_document_link_days = fields.Integer(
        string="Document link lifetime (days)",
        default=30,
        help="Replies are copied to the document that last sent a message in the "
        "conversation for this many days. 0 turns the copy off.",
    )

    @api.constrains("whatsapp_document_link_days")
    def _check_whatsapp_document_link_days(self):
        if any(gateway.whatsapp_document_link_days < 0 for gateway in self):
            raise ValidationError(
                self.env._("The document link lifetime cannot be negative.")
            )

    @api.depends("gateway_type", "whatsapp_version")
    def _compute_whatsapp_version_warning(self):
        for gateway in self:
            gateway.whatsapp_version_warning = gateway._whatsapp_version_warning()

    def _whatsapp_version_warning(self):
        self.ensure_one()
        if self.gateway_type != "whatsapp" or not self.whatsapp_version:
            return False
        try:
            major = int(str(self.whatsapp_version).split(".", 1)[0])
        except ValueError:
            return False
        if major >= GRAPH_API_FIRST_SAFE_VERSION:
            return False
        end_date = GRAPH_API_END_DATES.get(major)
        if end_date:
            return self.env._(
                "This Graph API version stops working on %(date)s; update it in "
                "Meta and here.",
                date=end_date,
            )
        # TODO Q-impl-1: the spec gives no end date for versions below 23.0.
        return self.env._(
            "This Graph API version is no longer supported by Meta; update it in "
            "Meta and here."
        )

    def _whatsapp_keywords(self, kind):
        """Normalised keywords of the gateway (R36)."""
        self.ensure_one()
        raw = (
            self.whatsapp_optout_keywords
            if kind == "opt_out"
            else self.whatsapp_optin_keywords
        )
        return {
            normalize_keyword(word) for word in (raw or "").split(",") if word.strip()
        } - {""}

    @api.model
    @api.readonly
    def web_name_search(
        self, name, specification, domain=None, operator="ilike", limit=100
    ):
        """R70: WhatsApp agents cannot read gateways (OCA: administrators only)
        but choose one in the composer, among those of their companies."""
        if not (
            self.env.context.get("whatsapp_composer")
            and self.env.user.has_group("mail_gateway.gateway_user")
            and not self.has_access("read")
            and self._whatsapp_picker_domain_allowed(domain)
        ):
            return super().web_name_search(
                name, specification, domain=domain, operator=operator, limit=limit
            )
        return self._whatsapp_picker_search(name, domain, operator, limit)

    @api.model
    def _whatsapp_picker_domain_allowed(self, domain):
        """Whether a gateway picker may evaluate the client's domain as
        superuser. A domain on any other field, such as the token, would tell
        the user about values they may not read."""
        return all(
            condition.field_expr in PICKER_DOMAIN_FIELDS
            for condition in Domain(domain or []).iter_conditions()
        )

    @api.model
    def _whatsapp_picker_search(self, name, domain, operator, limit):
        """The gateways of ``_whatsapp_gateways_for_user`` for a picker. The
        caller checks the user's group and the domain first."""
        allowed = self._whatsapp_gateways_for_user()
        domain = Domain.AND([domain or [], [("id", "in", allowed.ids)]])
        # sudo: only the names of the gateways the user may send with
        pairs = self.sudo().name_search(name, domain, operator, limit)
        return [
            {"id": gateway_id, "display_name": label, "__formatted_display_name": label}
            for gateway_id, label in pairs
        ]

    @api.model
    def _whatsapp_gateways_for_user(self):
        """R70: WhatsApp gateways of the user's allowed companies or without
        company. sudo: mail.gateway is readable only by administrators."""
        return (
            self.sudo()
            .search(
                [
                    ("gateway_type", "=", "whatsapp"),
                    ("company_id", "in", self.env.companies.ids + [False]),
                ]
            )
            .sudo(False)
        )
