# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.tools.misc import format_date

SOURCES = [
    ("in_person", "In person"),
    ("phone_call", "Phone call"),
    ("web_form", "Web form"),
    ("written", "Written"),
    ("customer_message", "Customer message (keyword)"),
    ("whatsapp_setting", "WhatsApp setting"),
    ("delivery_error", "Delivery error"),
    ("import", "Import"),
    ("other", "Other"),
]


class MailWhatsappConsent(models.Model):
    _name = "mail.whatsapp.consent"
    _inherit = ["mail.thread"]
    _description = "WhatsApp consent"
    _order = "change_date desc, id desc"
    _rec_name = "phone_sanitized"

    company_id = fields.Many2one(
        "res.company", default=lambda self: self.env.company, index=True
    )
    phone_sanitized = fields.Char(string="Number", index=True, tracking=True)
    whatsapp_user_id = fields.Char(string="BSUID", index=True)
    partner_id = fields.Many2one(
        "res.partner",
        string="Contact",
        compute="_compute_partner_id",
        store=True,
        compute_sudo=True,
    )
    state = fields.Selection(
        [("opt_in", "Opted in"), ("opt_out", "Opted out")],
        string="Consent",
        tracking=True,
    )
    marketing_stopped = fields.Boolean(
        tracking=True,
        readonly=True,
        help="The person stopped marketing messages in WhatsApp. Only Meta can "
        "change this.",
    )
    source = fields.Selection(SOURCES, tracking=True)
    note = fields.Text()
    change_date = fields.Datetime(string="Last change", readonly=True)
    change_user_id = fields.Many2one("res.users", string="Changed by", readonly=True)

    _company_phone_unique = models.UniqueIndex(
        "(COALESCE(company_id, 0), phone_sanitized) WHERE phone_sanitized IS NOT NULL",
        "There is already a consent for this number in this company.",
    )
    _company_bsuid_unique = models.UniqueIndex(
        "(COALESCE(company_id, 0), whatsapp_user_id) "
        "WHERE whatsapp_user_id IS NOT NULL",
        "There is already a consent for this WhatsApp user in this company.",
    )
    _identity_required = models.Constraint(
        "CHECK(phone_sanitized IS NOT NULL OR whatsapp_user_id IS NOT NULL)",
        "A consent needs a number or a WhatsApp user ID.",
    )

    @api.depends("phone_sanitized")
    def _compute_partner_id(self):
        Partner = self.env["res.partner"].with_context(active_test=False)
        for consent in self:
            consent.partner_id = (
                Partner.search(
                    [("phone_sanitized", "=", consent.phone_sanitized)], limit=1
                )
                if consent.phone_sanitized
                else False
            )

    @api.depends("phone_sanitized", "whatsapp_user_id")
    def _compute_display_name(self):
        for consent in self:
            consent.display_name = consent.phone_sanitized or consent.whatsapp_user_id

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    def _normalize_values(self, vals, company=None):
        vals = dict(vals)
        for name in ("phone_sanitized", "whatsapp_user_id"):
            if name in vals and not vals[name]:
                vals[name] = False
        phone = vals.get("phone_sanitized")
        if phone:
            if company is None:
                company = (
                    self.env["res.company"].browse(vals.get("company_id"))
                    or self.env.company
                )
            formatted = self.env["res.partner"]._phone_format(
                number=phone,
                country=company.country_id or self.env.company.country_id,
            )
            vals["phone_sanitized"] = formatted or phone
        if {"state", "marketing_stopped", "source"} & set(vals):
            vals.setdefault("change_date", fields.Datetime.now())
            vals.setdefault("change_user_id", self.env.user.id)
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._normalize_values(vals) for vals in vals_list])

    def write(self, vals):
        return super().write(self._normalize_values(vals, company=self.company_id[:1]))

    # ------------------------------------------------------------------
    # Lookups and changes (R31, R35-R38)
    # ------------------------------------------------------------------
    @api.model
    def _whatsapp_find(self, company, phone=False, bsuid=False):
        """R31: the consent of the company with the phone, else the BSUID."""
        Consent = self.sudo()
        company_id = company.id if company else False
        if phone:
            consent = Consent.search(
                [("company_id", "=", company_id), ("phone_sanitized", "=", phone)],
                limit=1,
            )
            if consent:
                return consent
        if bsuid:
            domain = [("company_id", "=", company_id), ("whatsapp_user_id", "=", bsuid)]
            if phone:
                # a consent of another number is not this person's (R30)
                domain.append(("phone_sanitized", "=", False))
            return Consent.search(domain, limit=1)
        return Consent

    def _whatsapp_bsuid_free(self, company, bsuid):
        return not self.sudo().search_count(
            [
                ("company_id", "=", company.id if company else False),
                ("whatsapp_user_id", "=", bsuid),
            ]
        )

    @api.model
    def _whatsapp_record(self, company, phone, bsuid, values):
        """Set values on the consent of the identity, creating it if missing."""
        consent = self._whatsapp_find(company, phone, bsuid)
        values = dict(values)
        if consent:
            if phone and not consent.phone_sanitized:
                values["phone_sanitized"] = phone
            if (
                bsuid
                and not consent.whatsapp_user_id
                and self._whatsapp_bsuid_free(company, bsuid)
            ):
                values["whatsapp_user_id"] = bsuid
            consent.write(values)
            return consent
        values.update(
            {
                "company_id": company.id if company else False,
                "phone_sanitized": phone or False,
                "whatsapp_user_id": bsuid
                if bsuid and self._whatsapp_bsuid_free(company, bsuid)
                else False,
            }
        )
        return self.sudo().create(values)

    @api.model
    def _whatsapp_attach_phone(self, company, phone, bsuid):
        """R30: a consent made for a BSUID gets the number once one arrives."""
        if not (phone and bsuid):
            return
        Consent = self.sudo()
        company_id = company.id if company else False
        consent = Consent.search(
            [
                ("company_id", "=", company_id),
                ("whatsapp_user_id", "=", bsuid),
                ("phone_sanitized", "=", False),
            ],
            limit=1,
        )
        if consent and not Consent.search_count(
            [("company_id", "=", company_id), ("phone_sanitized", "=", phone)]
        ):
            consent.phone_sanitized = phone

    def _whatsapp_summary(self):
        """R33: one line on the consent, for the composer."""
        lines = []
        consent = self[:1]
        sources = dict(self._fields["source"]._description_selection(self.env))
        date = format_date(self.env, consent.change_date) if consent.change_date else ""
        if consent.state == "opt_in":
            source = sources.get(consent.source)
            if source:
                lines.append(
                    self.env._(
                        "Opted in on %(date)s (%(origin)s)", date=date, origin=source
                    )
                )
            else:
                lines.append(self.env._("Opted in on %(date)s", date=date))
        elif consent.state == "opt_out":
            lines.append(self.env._("Opted out on %(date)s", date=date))
        else:
            lines.append(self.env._("No consent recorded"))
        if consent.marketing_stopped:
            lines.append(self.env._("Marketing messages stopped in WhatsApp"))
        return ". ".join(lines)

    @api.model
    def _whatsapp_block_reason(self, gateway, consent, template):
        """R32, R34: why a template cannot be sent, or False."""
        if not template:
            return False
        company = gateway.company_id or self.env.company
        if consent.state == "opt_out":
            return self.env._(
                "This person opted out of WhatsApp messages from %(company)s.",
                company=company.name,
            )
        marketing = template.category == "marketing"
        if marketing and consent.marketing_stopped:
            return self.env._("This person stopped marketing messages in WhatsApp.")
        needs_opt_in = gateway.whatsapp_consent_policy != "marketing" or marketing
        if needs_opt_in and consent.state != "opt_in":
            return self.env._(
                "This person has not opted in to WhatsApp messages from %(company)s.",
                company=company.name,
            )
        return False
