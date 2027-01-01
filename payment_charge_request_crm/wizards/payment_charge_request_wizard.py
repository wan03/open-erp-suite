# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The charge wizard on opportunities (R1.4, R3, R4, R6)."""

from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.payment_charge_request.wizards.payment_charge_request_wizard import (
    DESCRIPTION_MAX,
)


class PaymentChargeRequestWizard(models.TransientModel):
    _inherit = "payment.charge.request.wizard"

    lead_id = fields.Many2one("crm.lead", string="Opportunity", readonly=True)
    # R2: "Pedido" can be chosen on an opportunity.
    sale_order_id = fields.Many2one(
        readonly=False,
        domain="[('opportunity_id', '=', lead_id), ('opportunity_id', '!=', False),"
        " ('state', 'in', ('draft', 'sent', 'sale'))]",
    )
    creates_partner = fields.Boolean(compute="_compute_creates_partner")

    # ------------------------------------------------------------------ R3

    @api.model
    def _get_source_defaults(self, source):
        defaults = super()._get_source_defaults(source)
        if source._name == "crm.lead":
            defaults.update(self._get_lead_defaults(source))
        elif source._name == "sale.order" and source.opportunity_id:
            # R90: a charge of an order keeps the order's opportunity.
            defaults["lead_id"] = source.opportunity_id.id
        return defaults

    @api.model
    def _get_lead_defaults(self, lead):
        """R3: the opportunity's customer, name and company; its only open
        order when it has exactly one (R2, R4)."""
        if not lead.can_charge:
            raise UserError(
                self.env._(
                    "Only active opportunities that are neither won nor lost can be "
                    "charged."
                )
            )
        company = lead.company_id or self.env.company
        values = {
            "lead_id": lead.id,
            "sale_order_id": False,
            "partner_id": lead.partner_id.id,
            "company_id": company.id,
            "currency_id": company.currency_id.id,
            "description": (lead.name or "")[:DESCRIPTION_MAX],
            "amount": False,
            "expiry_date": False,
        }
        days = company.charge_default_validity_days
        if days > 0:
            values["expiry_date"] = fields.Datetime.now().replace(
                microsecond=0
            ) + timedelta(days=days)
        orders = lead.order_ids.filtered(
            lambda order: order.state in ("draft", "sent", "sale")
        )
        if len(orders) == 1 and orders.can_charge:
            values.update(self._lead_order_values(orders))
        return values

    @api.model
    def _lead_order_values(self, order):
        """R3, R4: an order chosen on an opportunity gives the amount, the
        currency, the customer and the concept ("Cotización S000xx" or
        "Pedido S000xx", maintainer's answer 2 on #270)."""
        order_values = self._get_order_defaults(order)
        return {
            key: order_values[key]
            for key in (
                "sale_order_id",
                "partner_id",
                "currency_id",
                "amount",
                "description",
            )
        }

    def _lead_default_descriptions(self):
        """The concepts the wizard itself proposes on an opportunity: its
        name and the concept of each of its orders. Any other concept was
        typed by the user."""
        self.ensure_one()
        # The user may not read every order of the opportunity; only the
        # labels are read, in the user's language.
        lead = self.lead_id._origin.sudo()
        concepts = {(lead.name or "")[:DESCRIPTION_MAX]}
        for order in lead.order_ids:
            concepts.add(order._charge_document_label())
        return concepts

    @api.onchange("sale_order_id")
    def _onchange_sale_order_id_lead(self):
        """R4: choosing "Pedido" sets amount, currency, customer and concept
        from the order, but keeps a concept the user typed (answer 2 on
        #270); clearing it restores the opportunity's."""
        if not self._is_lead_source():
            return
        lead = self.lead_id._origin
        if self.sale_order_id:
            values = self._lead_order_values(self.sale_order_id._origin)
            values.pop("sale_order_id")
            description = (self.description or "").strip()
            if description and description not in self._lead_default_descriptions():
                values.pop("description")
            self.update(values)
            return
        company = self.company_id
        self.update(
            {
                "amount": False,
                "currency_id": company.currency_id.id,
                "partner_id": lead.partner_id.id,
                "description": (lead.name or "")[:DESCRIPTION_MAX],
            }
        )

    # ------------------------------------------------------------------ R6

    @api.depends("lead_id", "partner_id", "source_model", "sale_order_id")
    def _compute_creates_partner(self):
        for wizard in self:
            wizard.creates_partner = wizard._charge_creates_partner()

    def _is_lead_source(self):
        """Started from an opportunity (not from an order that has one)."""
        self.ensure_one()
        return bool(self.lead_id and self.source_model == "crm.lead")

    def _charge_creates_partner(self):
        """R6: an opportunity without customer gets one at "Crear enlace"."""
        self.ensure_one()
        return bool(
            self._is_lead_source()
            and not self.partner_id
            and not self.lead_id.partner_id
            and not self.sale_order_id
        )

    def _lead_has_customer_name(self):
        lead = self.lead_id
        return bool(lead.contact_name or lead.partner_name or lead.email_from)

    @api.depends("lead_id")
    def _compute_readonly_flags(self):
        res = super()._compute_readonly_flags()
        for wizard in self:
            if wizard._charge_creates_partner():
                wizard.partner_readonly = True
        return res

    @api.depends("lead_id")
    def _compute_messages(self):
        return super()._compute_messages()

    def _get_blocking_messages(self):
        messages = super()._get_blocking_messages()
        if self._charge_creates_partner() and not self._lead_has_customer_name():
            messages.insert(
                0,
                self.env._(
                    "Give the customer's name on the opportunity before charging."
                ),
            )
        return messages

    def _get_info_messages(self):
        infos, open_charges = super()._get_info_messages()
        if self._charge_creates_partner():
            infos.insert(
                0, self.env._("A contact will be created from this opportunity.")
            )
        return infos, open_charges

    def _get_providers(self, amount=None):
        """R41 before the customer exists: the providers offered to a payer
        of no particular country."""
        self.ensure_one()
        if self._charge_creates_partner() and self.currency_id:
            return self.env["payment.charge.request"]._get_compatible_providers_for(
                self.company_id,
                self.env["res.partner"],
                self.amount if amount is None else amount,
                self.currency_id,
                self.provider_ids,
            )
        return super()._get_providers(amount=amount)

    @api.depends("lead_id")
    def _compute_preview(self):
        """R9: the preview also before the customer exists (R6)."""
        res = super()._compute_preview()
        for wizard in self.filtered(
            lambda w: w._charge_creates_partner() and w.currency_id
        ):
            providers = wizard._get_providers()
            expiry = False
            if wizard.expiry_date:
                expiry = (
                    self.env["payment.charge.request"]
                    .new(
                        {
                            "expiry_date": wizard.expiry_date,
                            "tz": self.env.user.tz,
                            "user_id": self.env.user.id,
                        }
                    )
                    ._format_expiry()
                )
            values = self._summary_values(
                company=wizard.company_id,
                reference=False,
                description=wizard.description,
                document=wizard._get_document_label(),
                amount=wizard.amount,
                currency=wizard.currency_id,
                expiry=expiry,
                test_mode=any(p.state == "test" for p in providers),
            )
            wizard.preview_html = self.env["ir.qweb"]._render(
                "payment_charge_request.charge_summary", values
            )
            wizard.method_names = ", ".join(providers.mapped("name"))
        return res

    def _check_ready(self):
        """R6: the customer is made at "Crear enlace"; until then, every
        other check of R2, R5 and R7."""
        # TODO: question to the spec: these checks repeat step 1's without
        # a customer; a hook in step 1 would remove the copy.
        self.ensure_one()
        if not self._charge_creates_partner():
            return super()._check_ready()
        env = self.env
        if self.company_id not in env.user.company_ids:
            raise AccessError(env._("You cannot create a charge in this company."))
        if not self.currency_id:
            raise UserError(env._("Choose the currency."))
        if self.currency_id.compare_amounts(self.amount, 0) <= 0:
            raise UserError(env._("The amount must be above zero."))
        if not (self.description or "").strip():
            raise UserError(env._("Give the concept of the charge."))
        messages = self._get_blocking_messages()
        if messages:
            raise UserError("\n".join(messages))

    def _before_create_link(self):
        """R6: Community makes the contact from the opportunity."""
        res = super()._before_create_link()
        if self._charge_creates_partner():
            self._check_ready()
            lead = self.lead_id
            lead.check_access("write")
            lead._handle_partner_assignment(create_missing=True)
            self.partner_id = lead.partner_id
        return res

    # ------------------------------------------------------------------ R10

    def _prepare_charge_values(self):
        values = super()._prepare_charge_values()
        values["lead_id"] = self.lead_id.id
        return values
